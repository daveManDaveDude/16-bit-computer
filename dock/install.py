"""Two-step upgrade from standalone Beacon. The default is an offline preview."""
import argparse
from hashlib import sha256
from pathlib import Path
import time

from d16.board import safe_to_start
from tools import flash, station
from tools.board import Board, connect
from tools.tang import Link, Tap, read_fs
from . import board, media

OLD = 0x55D9
BLANK = b"\xff" * flash.PAGE


def plan(before, resident, cart):
    """Validate every target page before enabling even the first write."""
    if len(before) != flash.CAPACITY:
        raise ValueError("Expected a complete 8 MiB backup")
    flash.usercode(before)
    station.check_image(before[station.BASE:station.END])
    for slot in range(station.SLOTS + 1):
        station.record(before, slot)
    station.check_image(resident)
    media.unpack(cart)
    if (not station.FILES_END <= media.SYSTEM < media.SYSTEM+len(resident) <= media.CART
            or media.CART+len(cart) > flash.CAPACITY):
        raise ValueError("Overlapping flash volumes")
    after = bytearray(before)
    changes = []
    for base, data in ((media.SYSTEM, resident), (media.CART, cart)):
        after[base:base+len(data)] = data
        for p in range(base, base+len(data), flash.PAGE):
            have = before[p:p+flash.PAGE]
            if have == after[p:p+flash.PAGE]:
                continue
            if have != BLANK:
                raise ValueError(f"Nonblank data at {p:#08x}. No pages will be changed.")
            changes.append(p)
    # Commit the two identifying pages only after both bodies have been checked.
    headers = (media.SYSTEM + station.SIZE, media.CART)
    return bytes(after), sorted(changes, key=lambda p: p in headers)


class Stage(flash.BootFlash):
    """Limited to specific previously blank pages. Erase is never enabled."""
    permitted = frozenset()

    def _allows(self, address, erase):
        return (not erase and address in self.permitted and
                (media.SYSTEM <= address < media.SYSTEM+station.SIZE+flash.SECTOR or
                 media.CART <= address < flash.CAPACITY))

    def stage(self, before, resident, cart):
        after, pages = plan(before, resident, cart)
        self.preflight()
        if not pages:
            print("Both volumes already match both reads. Skipped all writes.")
            return after
        self.permitted = set(pages)
        try:
            print(f"Preparing {len(pages):,} blank pages. Keep USB power connected.",flush=True)
            for i, p in enumerate(pages, 1):
                if self.read(p, flash.PAGE) != BLANK:
                    raise OSError(f"Flash changed at {p:#08x}")
                body = after[p:p+flash.PAGE]
                self._program(p, body)
                self.permitted.remove(p)
                if self.read(p, flash.PAGE) != body:
                    raise OSError(f"Page verification failed at {p:#08x}")
                if i % 512 == 0 or i == len(pages):
                    print(f"Verified {i:,} of {len(pages):,} pages", flush=True)
        finally:
            self.permitted = frozenset()
        if flash.collect(self,flash.CAPACITY,2048,"Verify staged data") != after:
            raise OSError("Full readback after staging failed")
        print("All 8 MiB verified. Startup, original Beacon disc and documents unchanged.",flush=True)
        return after


def startup(wire, code):
    data = wire.translate(flash.REVERSE)
    if len(data) != flash.STREAM_SIZE or flash.usercode(data) != code:
        raise ValueError("Inconsistent resident bitstream")
    return data


def change(tap, serial, action, payload, config, folder):
    """Back up twice. Stage and install deliberately cannot happen in the same call."""
    if action not in ("stage","install"):
        raise ValueError("Unknown flash operation")
    path, wire, code = config
    target = startup(wire, code)
    chip = Stage(tap) if action == "stage" else flash.BootFlash(tap)
    prior = None
    writing = False
    verified = False
    try:
        chip.begin()
        chip.preflight()
        file, before = flash.backup(chip, flash.NOR_ID, serial, folder)
        if flash.load_backup_bytes(file, serial) != before:
            raise OSError("Disk backup could not be revalidated")
        prior = flash.usercode(before)
        print(f"Existing startup {prior:04X}. Recovery file {file}",flush=True)
        if prior != OLD and before[:flash.STREAM_SIZE] != target:
            raise ValueError(f"Expected standalone Beacon {OLD:04X} or this resident build")
        if read_fs(path) != (wire, code):
            raise OSError("Configuration changed during backup")
        if action == "stage":
            chip.stage(before, *payload)
            tap.load(path)
        else:
            if plan(before,*payload)[1]:
                raise ValueError("Missing resident data. Stage and test both volumes first.")
            writing = True
            if chip.replace(before, target+before[flash.STREAM_SIZE:flash.WINDOW]) != code:
                raise OSError("Startup ID mismatch")
            verified = True
            chip.reload(code)
    except BaseException:
        if verified:
            print("Flash verified. Automatic reload could not be confirmed.")
        elif writing:
            print("Startup update incomplete. Keep the verified backup for Restore Startup.cmd.")
        else:
            print("Startup unchanged. Restarting the previous image.",flush=True)
            if prior is not None and chip.status() == 0:
                chip.reload(prior)
            elif prior is None:
                tap.instruction(0x3c)
                tap.instruction(2)
        raise


def update(action, serial, payload, config, folder=flash.ROOT/"backups"):
    if action not in ("stage","install","sram"):
        raise ValueError("Unknown resident operation")
    # Exclude another controller while testing for live documents and saving.
    with Link("B",serial) as lock:
        with connect(lock.serial,wait_startup=True) as live:
            safe_to_start(live)
            if action == "install":
                # Require the actual candidate to be running for promotion.
                board.wait_home(live)
                if live.tap.register(0x13) != config[2]:
                    raise OSError("Run this exact configuration in SRAM before installation")
        with Link("A",lock.serial) as link:
            tap = Tap(link)
            tap.probe()
            if action == "sram":
                if read_fs(config[0]) != config[1:]:
                    raise OSError("Configuration changed after confirmation")
                tap.load(config[0])
            else:
                change(tap,link.serial,action,payload,config,folder)
            time.sleep(.2)
            tap.select_user()
            try:
                probe = Board(tap)
                probe.scan()
                print(board.wait_home(probe))
                print(f"Beacon {config[2]:04X} is ready. Open Keyboard and Mouse.cmd for input.")
            finally:
                tap.instruction(2)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    actions = ap.add_mutually_exclusive_group()
    actions.add_argument("--stage",action="store_true",help="prepare unused flash pages, then test in SRAM")
    actions.add_argument("--sram",action="store_true",help="test previously staged data in volatile SRAM")
    actions.add_argument("--install",action="store_true",help="make the tested resident configuration permanent")
    ap.add_argument("--serial")
    ap.add_argument("--wad",type=Path)
    args = ap.parse_args(argv)
    config = board.hardware()
    data = startup(*config[1:])
    code = config[2]
    print(f"Beacon + D16    {code:04X}    {sha256(data).hexdigest()}")
    payload = None if args.sram else media.build(args.wad)
    if args.stage:
        action, token = "stage","STAGE D16"
        print("Back up all flash, write only blank pages for the two volumes and load SRAM.")
        print("Powering off will return to the previous startup image.")
    elif args.sram:
        action, token = "sram",f"SRAM {code:04X}"
        print("Restart temporarily with the previously staged volumes. No flash writes.")
    elif args.install:
        action, token = "install",f"FLASH {code:04X}"
        print("Back up all flash and replace startup only. Run after testing in SRAM.")
    else:
        print("Offline preview only. Use --stage to prepare and test, then --install to keep.")
        return
    print("Save your work and close the controls. HDMI will go dark during the restart.")
    print("Keep USB power connected until verification finishes. Press Enter to cancel.")
    if input(f"To proceed type {token} > ").strip() != token:
        print("Cancelled. No board access.")
        return
    update(action,args.serial,payload,config)


if __name__ == "__main__":
    try:
        main()
    except (OSError,ValueError,KeyError) as exc:
        raise SystemExit(f"Resident operation stopped. {exc}") from exc
    except EOFError:
        raise SystemExit("Cancelled.")
