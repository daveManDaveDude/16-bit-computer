"""Tang Nano 20K Windows transport. Boot flash commands live in tools.flash.

MPSSE wire format: FTDI AN_108. TAP sequence: Gowin TN653 / UG290.
With other drivers use openFPGALoader -b tangnano20k -m build/genesis.fs.
"""
import argparse
import ctypes as c
import os
from pathlib import Path
import re
import struct
import subprocess
import time

CHIP = 0x0000081B


def read_fs(path):
    return parse_fs(path.read_bytes())


def parse_fs(data):
    """Read the uncompressed, bit-serial Apicula output for this part only."""
    lines = data.decode("ascii").splitlines()
    checksum = next((int(s.split()[-1], 16) for s in lines if s.startswith("//CheckSum:")), None)
    rows = [s.strip() for s in lines if s.strip() and not s.startswith("//")]
    if (checksum is None or len(rows) < 1358 or any(len(s) % 8 or not re.fullmatch("[01]+", s)
                                                   for s in rows)
            or int(rows[2], 2) != 0xa5c3 or int(rows[3], 2) != (6 << 56 | CHIP)
            or int(rows[-5], 2) != (10 << 56 | checksum)
            or int(rows[-3], 2) != 0x08000000):
        raise ValueError("Expected a complete GW2A-18C .fs from gowin_pack")
    # MPSSE shifts out least significant bit first. The file is in wire order.
    payload = b"".join(int(r, 2).to_bytes(len(r) // 8, "big") for r in rows)
    reverse = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
    return payload.translate(reverse), checksum


def checked(status):
    if status:
        raise OSError(f"FTDI D2XX error {status}. Is another application using the board?")


def driver():
    if os.name != "nt":
        raise OSError("The Tang USB bridge uses Windows and the FTDI D2XX driver.")
    try:
        return c.WinDLL(str(Path(os.environ["SystemRoot"]) / "System32" / "ftd2xx.dll"))
    except OSError as exc:
        raise OSError("Cannot load ftd2xx.dll. Check the Windows FTDI D2XX driver.") from exc


class NotDetected(OSError):
    """A device may still be appearing after USB power-up."""


def device_list(dll):
    """Refresh D2XX without opening, resetting or reconfiguring any USB device."""
    count = c.c_uint()
    checked(dll.FT_CreateDeviceInfoList(c.byref(count)))
    devices = []
    for index in range(count.value):
        fields = [c.c_uint() for _ in range(4)]
        sn, desc = c.create_string_buffer(64), c.create_string_buffer(128)
        checked(dll.FT_GetDeviceInfoDetail(index, *(c.byref(f) for f in fields),
                                            sn, desc, c.byref(c.c_void_p())))
        devices.append((fields[0].value, fields[2].value, sn.value, desc.value))
    return devices


def select_channel(devices, channel, serial=None):
    """Refuse ambiguous selections. A is the JTAG interface, B the UART."""
    candidates = []
    busy = False
    for flags, usb_id, sn, desc in devices:
        # Windows may hide the ID, name and serial of a channel in use.
        if flags & 1 and not sn:
            busy = True
            continue
        if usb_id != 0x04036010 or not sn.endswith(channel.encode()):
            continue
        if serial is not None and sn[:-1] != serial.encode("ascii"):
            continue
        if serial is None and b"USB Debugger" not in desc:
            continue
        candidates.append((flags, sn))
    if len(candidates) > 1:
        raise OSError(f"Found {len(candidates)} Tang USB Debugger {channel} channels. "
                      "Connect just one Tang or select it with --serial.")
    if candidates and not candidates[0][0] & 1:
        return candidates[0][1]
    if candidates or busy:
        raise OSError(f"Tang USB Debugger {channel} unavailable. An FTDI channel is in use.\n"
                      "If Keyboard and Mouse is already open, use that window. "
                      "Otherwise close other Tang tools or serial terminals and retry.")
    target = " for the selected serial number" if serial else ""
    raise NotDetected(f"Tang USB Debugger {channel} not detected{target}.\n"
                      "Check Device Manager. If you see Unknown USB Device or Code 43, "
                      "try a different USB port directly on the PC and a known USB data cable.\n"
                      "Disconnecting USB power loses unsaved work in RAM.")


def debugger(dll, channel, serial=None):
    return select_channel(device_list(dll), channel, serial)


def failed_usb_ports():
    """Look for a *present* Code 43 on a port previously used by an FT2232.

    Windows retains disconnected device entries. A failed descriptor does
    not identify the board, so a port match is a clue only. Query these
    two IDs without opening a handle or returning device serial numbers.
    """
    if os.name != "nt":
        return []
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    query = r"""
$usb = Get-PnpDevice -InstanceId 'USB\VID_0000&PID_0002\*','USB\VID_0403&PID_6010\*' -ErrorAction SilentlyContinue
foreach ($device in $usb) {
    $port = (Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data
    if ($device.InstanceId -like 'USB\VID_0403*') { "FTDI $port" }
    elseif ($device.Present -and [int]$device.ConfigManagerErrorCode -eq 43) { "ERROR $port" }
}
"""
    try:
        result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", query],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=6,
                                encoding="ascii", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode:
        return []
    known, failed = set(), set()
    for line in result.stdout.splitlines():
        if re.fullmatch(r"(FTDI|ERROR) Port_#\d+\.Hub_#\d+", line):
            kind, port = line.split()
            (known if kind == "FTDI" else failed).add(port)
    return sorted(known & failed)


def usb_pair(serial=None, timeout=3):
    """Wait briefly for both interfaces of the same board, before any SRAM load."""
    return _usb_ready(serial, timeout, require_a=True)


def usb_uart(serial=None, timeout=3):
    """Select input channel B independently of the programming interface."""
    return _usb_ready(serial, timeout, require_a=False)


def _usb_ready(serial, timeout, *, require_a):
    dll = driver()
    until = time.monotonic() + timeout
    while True:
        devices = device_list(dll)
        try:
            selected = serial
            if require_a:
                a = select_channel(devices, "A", serial)
                selected = a[:-1].decode("ascii")
            b = select_channel(devices, "B", selected)
            return b[:-1].decode("ascii")
        except NotDetected as exc:
            if time.monotonic() >= until:
                ports = failed_usb_ports()
                if ports:
                    raise NotDetected("Windows reports Code 43 for an unknown USB device at "
                                      + ", ".join(ports) + ".\nAn FTDI debugger used this port "
                                      "before. This could be the Tang.\n" + str(exc)) from exc
                raise
            time.sleep(.25)


class Link:
    def __init__(self, channel, serial=None):
        self.dll = driver()
        self.handle = c.c_void_p()
        name = debugger(self.dll, channel, serial)
        self.serial = name[:-1].decode("ascii")
        checked(self.dll.FT_OpenEx(name, 1, c.byref(self.handle)))
        try:
            self.call("SetTimeouts", 1000, 5000)
            self.call("SetLatencyTimer", 2)
            self.call("Purge", 3)
            if channel == "A":
                self.call("SetBitMode", 0, 0)
                self.call("SetBitMode", 0, 2)
                time.sleep(0.05)
                # 60 MHz base, 5 MHz clock. TCK, TDI and TMS are outputs.
                self.write(bytes.fromhex("8a 86 05 00 80 08 0b 85 4b 05 1f"))
            else:
                self.call("SetBaudRate", 115200)
                self.call("SetDataCharacteristics", 8, 0, 0)
                self.call("SetFlowControl", 0, 0, 0)
        except BaseException:
            self.call("Close")
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.call("Close")

    def call(self, function, *args):
        checked(getattr(self.dll, "FT_" + function)(self.handle, *args))

    def write(self, data):
        sent = c.c_uint()
        self.call("Write", data, len(data), c.byref(sent))
        if sent.value != len(data):
            raise OSError(f"Short FTDI write ({sent.value} of {len(data)})")

    def read(self, size=None):
        n = c.c_uint()
        if size is None:
            self.call("GetQueueStatus", c.byref(n))
            size = min(n.value, 65536)
            if not size:
                return b""
        buf = c.create_string_buffer(size)
        self.call("Read", buf, size, c.byref(n))
        if n.value != size:
            raise OSError(f"Short FTDI read ({n.value} of {size})")
        return buf.raw


class Tap:
    """All operations enter and leave Run-Test/Idle."""
    def __init__(self, link):
        self.link = link

    def instruction(self, value):
        # Select IR, shift seven bits then the last bit with TMS high, update,
        # return to Idle and provide six clocks before the next operation.
        self.link.write(bytes([0x4b, 3, 3, 0x1b, 6, value, 0x4b, 2, 3 | (value & 128),
                               0x4b, 5, 0]))

    def register(self, ir):
        self.instruction(ir)
        return self.exchange(0xffffffff, 4)

    def exchange(self, value, size):
        return int.from_bytes(self.shift(value.to_bytes(size, "little")), "little")

    def shift(self, data, enter=b"\x4b\x02\x01"):
        # Shift n-1 bytes, 7 bits, then the last bit with TMS, flushing USB.
        size=len(data)
        body=bytes([0x39])+struct.pack("<H",size-2)+data[:-1] if size>1 else b""
        self.link.write(enter+body+bytes([0x3b, 6, data[-1], 0x6b, 0, 1 | (data[-1] & 128),
                                         0x4b, 1, 1, 0x87]))
        raw = self.link.read(size + 1)
        high = (raw[-2] >> 1) | (raw[-1] & 128)
        return raw[:-2] + bytes([high])

    def user(self, command, size):
        """Gowin ER1 registers both ends. Reserve the top bit as wire padding."""
        return self.exchange((command & 0xffff) << (size*8 - 17), size) >> 1

    def select_user(self):
        self.link.write(bytes.fromhex("86 1d 00"))
        self.instruction(0x42)

    def bars_test(self, serial):
        time.sleep(0.15)
        self.select_user()
        try:
            previous = None
            with Link("B", serial) as uart:
                for ch in (0x5a, 0x33, 0x5a):
                    uart.write(bytes([ch]))
                    time.sleep(.05)
                    reply = self.user(0, 8)
                    if (reply >> 8) & 255 != ch:
                        raise OSError("No serial input detected in the FPGA")
            for i in range(1000):
                value = (i * 1729 + 37) & 65535
                data = self.user(value, 8)
                if previous is not None and data >> 32 != (0x5ac30000 | previous):
                    raise OSError(f"Unexpected scan {data:016x}, expected echo {previous:04x}")
                previous = value
            print("JTAG echo and FPGA serial reception passed")
            frames = set()
            for i in range(40):
                status = self.user(0, 8)
                if status & 0xe0 != 0xe0:
                    raise OSError("PLL unlocked or video reset")
                frames.add((status >> 2) & 7)
                time.sleep(.02)
            if len(frames) < 7:
                raise OSError("Raster is not advancing")
            print("PLL locked, raster running")
        finally:
            self.instruction(2)

    def probe(self):
        chip = self.register(0x11)
        if chip & 0x0fffffff != CHIP:
            raise OSError(f"Unexpected JTAG ID {chip:08x}, expected GW2A(R)-18C")
        print(f"GW2A(R)-18C ID {chip:08x}, status {self.register(0x41):08x}, "
              f"usercode {self.register(0x13):08x}")

    def data(self, payload):
        self.link.write(bytes.fromhex("4b 02 01"))
        for i in range(0, len(payload) - 1, 2048):
            block = payload[i:min(i+2048, len(payload)-1)]
            self.link.write(struct.pack("<BH", 0x19, len(block)-1) + block)
        last = payload[-1]
        self.link.write(bytes([0x1b, 6, last, 0x4b, 2, 3 | (last & 128)]))

    def wait_status(self, mask, desired, *, timeout=1, interval=0):
        until = time.monotonic() + timeout
        while True:
            status = self.register(0x41)
            if status & mask == desired:
                return
            if time.monotonic() >= until:
                raise OSError(f"Configuration timeout, status {status:08x}, want {mask:x}={desired:x}")
            if interval:
                time.sleep(interval)

    def clear_sram(self):
        self.instruction(0x15)  # enter configuration
        self.wait_status(0x80, 0x80)
        self.instruction(0x05)  # erase *SRAM*
        self.instruction(0x02)
        self.wait_status(0x20, 0x20)
        for ir in (0x09, 0x02, 0x3a, 0x02):
            self.instruction(ir)
        self.wait_status(0x80, 0)

    def load(self, path):
        payload, checksum = read_fs(path)
        self.probe()
        print(f"Writing {path.name} to volatile SRAM ({len(payload)} bytes, {checksum:04x})",
              flush=True)
        self.clear_sram()
        for ir in (0x15, 0x12, 0x17):  # enable, initialise address, shift bitstream
            self.instruction(ir)
        self.data(payload)
        self.instruction(0x0a)
        self.data(struct.pack("<I", checksum))
        for ir in (0x08, 0x3a, 0x02):
            self.instruction(ir)
        self.wait_status(0x208f, 0x2000)  # DONE, not in edit mode, no error flags
        self.probe()
        if self.register(0x13) != checksum:
            raise OSError("USERCODE mismatch after SRAM upload")
        print("DONE and USERCODE verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="USB debugger serial without the channel suffix")
    parser.add_argument("--usb", action="store_true", help="check both USB channels without opening the board")
    parser.add_argument("--sram", type=Path, help="load an Apicula-built .fs temporarily")
    parser.add_argument("--bars-test", action="store_true", help="check bars keyboard and raster")
    args = parser.parse_args()
    if args.usb:
        if args.sram or args.bars_test:
            parser.error("Use --usb alone or with --serial.")
        try:
            usb_pair(args.serial)
        except OSError as exc:
            raise SystemExit(str(exc)) from exc
        print("Tang USB Debugger A and B are both available. No board changes made.")
        return
    with Link("A", args.serial) as link:
        if args.sram:
            Tap(link).load(args.sram)
        else:
            Tap(link).probe()
        if args.bars_test:
            Tap(link).bars_test(args.serial)


if __name__ == "__main__":
    main()
