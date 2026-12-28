"""Load or reconnect to a volatile cartridge using the Tang's stock debugger."""
import argparse
import json
import struct
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

from tools.board import connect
from tools.hdmi import PROFILES
from tools.tang import read_fs, usb_pair
from tools.desk import encode
from .assets import WORK,ROOT
from .build import build, ROM_AT
from .rtl import sha, INPUTS

BLOCK=65536
WIDTH=40
# The low bit reserves a second packet on every line, including when
# the transmitter has no metadata and sends an explicit null packet.
AUDIO_PROFILES={n:PROFILES[n] for n in ("late","compact","paired")}
AUDIO_PROFILES["late-paired"]=PROFILES["late"] | 1
# Match the tested 55D9 desktop, including the position of audio packets.
DEFAULT_PROFILE="compact"
LINK_MODE=0x80 | AUDIO_PROFILES[DEFAULT_PROFILE]


@dataclass
class Status:
    pointer:int
    flags:int
    crc:int
    pc:int
    frames:int
    picture:int
    cost:int
    state:int
    accepted:int
    rejected:int
    keys:int
    value:int
    address:int
    sound:int
    meter:int
    events:int

    @property
    def busy(self):
        return bool(self.flags & 1)

    @property
    def running(self):
        return bool(self.flags & 2)

    @property
    def online(self):
        return bool(self.flags & 4)

    @property
    def healthy(self):
        return self.flags & 56 == 32

    @classmethod
    def decode(cls,raw):
        words=struct.unpack("<20H",raw.to_bytes(WIDTH,"little"))
        if words[6:8]!=(0xd016,0x4716) or words[19]>>8!=0x16:
            raise OSError("The Tang is not running the D16 cartridge hardware.")
        return cls(raw&0x1fffff,raw>>21&63,raw>>32&0xffffffff,*words[4:6],
                   raw>>128&0xffffffff,raw>>160&0xffffff,words[11]>>8,
                   *words[12:19],words[19]&255)


def message(op,payload=0):
    # The on-chip TAP registers the last bit separately. Reserve a wire
    # padding bit above the 272-bit write register.
    return ((op<<256)|payload)<<47


def packet(buf):
    if len(buf)!=32:
        raise ValueError("A cartridge packet must be exactly 32 bytes")
    raw=message(0xd102,int.from_bytes(buf,"little")).to_bytes(WIDTH,"little")
    return (b"\x4b\x02\x01\x19\x26\x00"+raw[:-1]+
            bytes((0x1b,6,raw[-1],0x4b,0,1|(raw[-1]&128),0x4b,1,1)))


def report(keys=0,turn=0,warp=0,command=0):
    if not (0<=keys<=65535 and -128<=turn<=127 and 0<=warp<=9 and 0<=command<=4):
        raise ValueError("Invalid D16 controls")
    return encode(struct.pack("<BHbBB",0xd6,keys,turn,warp,command))


class Console:
    def __init__(self,board):
        self.tap=board.tap

    def scan(self,op=0,payload=0):
        raw=self.tap.exchange(message(op,payload),WIDTH)>>1
        return Status.decode(raw)

    def wait(self,condition,timeout=3):
        deadline=time.monotonic()+timeout
        while True:
            status=self.scan()
            if condition(status):
                return status
            if time.monotonic()>deadline:
                raise TimeoutError(f"Cartridge timeout. Last status {status}")
            time.sleep(.002)

    def inspect(self,address):
        self.scan(0xd105,address)
        s=self.wait(lambda v:v.address==address and v.state==7)
        return s.value

    def configure_link(self):
        """Select the same held 720p60 profile as Beacon before starting the G16."""
        self.scan(0xad00 | LINK_MODE)
        try:
            self.scan(0xae01)
            # The request crosses clock domains and latches at vertical blank.
            self.wait(lambda s:s.healthy and (s.meter & 0x8ff)==(0x800 | LINK_MODE),timeout=.5)
        finally:
            self.scan(0xae00)

    def verify(self,start,words):
        self.scan(0xd103,(words<<32)|start)
        return self.wait(lambda s:not s.busy)

    def block(self,offset,chunk,reuse=False):
        if (offset<0 or offset%32 or not chunk or len(chunk)%32 or
                len(chunk)>BLOCK or offset+len(chunk)>0x800000):
            raise ValueError("Invalid cartridge block alignment")
        expected=zlib.crc32(chunk)
        start=offset//4
        words=len(chunk)//4
        end=(start+words)&0x1fffff
        if reuse:
            checked=self.verify(start,words)
            if checked.pointer==end and checked.crc==expected:
                return False
        nonempty=any(chunk)
        if nonempty:
            stream=b"".join(packet(chunk[i:i+32]) for i in range(0,len(chunk),32))
        for divider in (5,9,14,29):
            self.scan(0xd101,start)
            if nonempty:
                # Write-only MPSSE bursts. Restore the conservative probe
                # clock before checking address and reading back from the SDR.
                self.tap.link.write(bytes((0x86,divider,0)))
                try:
                    for i in range(0,len(stream),32768):
                        self.tap.link.write(stream[i:i+32768])
                finally:
                    self.tap.link.write(b"\x86\x1d\x00")
            else:
                self.scan(0xd106,words)
            written=self.wait(lambda s:not s.busy)
            if written.pointer==end:
                checked=self.verify(start,words)
                if checked.pointer==end and checked.crc==expected:
                    return True
                print(f"Retrying at {offset:06x}, CRC {checked.crc:08x} expected {expected:08x}",flush=True)
            else:
                print(f"Retrying at {offset:06x}, cursor {written.pointer:06x} expected {end:06x}",flush=True)
        raise OSError(f"D16 RAM verification failed at {offset:06x}. Cartridge stopped.")

    def copy(self,offset,data,reuse=False):
        padded=data+bytes(-len(data)%32)
        sent=0
        for pos in range(0,len(padded),BLOCK):
            block=padded[pos:pos+BLOCK]
            if self.block(offset+pos,block,reuse):
                sent+=len(block)
            if ((pos//BLOCK)%16==15 or pos+BLOCK>=len(padded)):
                print(f"  {min(len(padded),pos+BLOCK):,} / {len(padded):,} bytes verified",flush=True)
        if reuse:
            print(f"  {sent:,} bytes changed",flush=True)

    def start(self):
        self.scan(0xd104,0x4716)
        first=self.wait(lambda s:s.online and s.frames>0)
        game=self.wait(lambda s:s.frames!=first.frames)
        if not game.healthy:
            raise OSError(f"Hardware diagnostic error {game}")
        return game

    def stop(self):
        self.scan(0xd100)
        return self.wait(lambda s:not s.running and not s.busy)


def hardware():
    file=WORK/"cart.fs"
    info=WORK/"board.json"
    archive=ROOT/"release"/"Genesis16.zip"
    if not file.exists() and not info.exists() and archive.exists():
        with ZipFile(archive) as z:
            try:
                descriptor=z.read("Genesis16/build/d16/board.json")
                binary=z.read("Genesis16/build/d16/cart.fs")
            except KeyError as exc:
                raise OSError("No D16 image in this release. Run python -m d16.rtl first.") from exc
        WORK.mkdir(parents=True,exist_ok=True)
        info.write_bytes(descriptor)
        file.write_bytes(binary)
    manifest=json.loads(info.read_bytes())
    if set(manifest["inputs"])!=set(INPUTS) or any(sha(p)!=v for p,v in manifest["inputs"].items()):
        raise OSError("D16 hardware sources changed. Rebuild with python -m d16.rtl.")
    if sha("build/d16/cart.fs")!=manifest["bitstream"]:
        raise OSError("D16 bitstream does not match the build manifest.")
    read_fs(file)
    return file


def run(serial=None,path=None,*,reload=False):
    program=hardware()
    build(path)
    serial=usb_pair(serial)
    start=time.monotonic()
    if reload:
        with connect(serial) as board:
            console=Console(board)
            console.scan()
            require_image(board,program)
            console.stop()
    else:
        with connect(serial,wait_startup=True) as board:
            if usercode(board)!=read_fs(program)[1]:
                safe_to_start(board)
    with connect(serial,None if reload else program) as board:
        console=Console(board)
        status=console.scan()
        if status.running or not status.healthy:
            raise OSError(f"Unexpected cartridge state {status}")
        console.configure_link()
        print("Verifying local media in SDRAM",flush=True)
        console.copy(0,(WORK/"media.bin").read_bytes(),reuse=reload)
        print("Transferring G16 program",flush=True)
        console.copy(ROM_AT,(WORK/"program.bin").read_bytes())
        game=console.start()
        print(f"First frames received after {time.monotonic()-start:.1f} s",flush=True)
        print(game)
        return game


def require_image(board,program):
    if usercode(board)!=read_fs(program)[1]:
        raise OSError("The running FPGA image differs. Reload it with --sram first.")


def usercode(board):
    try:
        return board.tap.register(0x13)
    finally:
        board.tap.select_user()


def safe_to_start(board):
    """Check the desktop before a launcher can replace the running session."""
    from tools.beacon import Desktop
    from genesis.glimmer import compile_file
    revision=board.ask(0x5004)[5:]
    if revision==[0x4704,0x534c]:
        from dock.board import safe_to_restart
        return safe_to_restart(board)
    if revision not in ([0x4702,0x534c],[0x4703,0x534c]):
        return
    info=Desktop(board).check()
    if info.status==1 or info.mode:
        raise OSError("Return to the Beacon desktop and wait for the current task to finish.")
    if info.mounted:
        symbols=compile_file(ROOT/"desktop/main.gl").symbols
        if any(board.read(symbols[k][0]) for k in ("changed","task","modal")):
            raise OSError("Save your work and close any Beacon prompts before starting D16.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial")
    p.add_argument("--wad",type=Path)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--sram",action="store_true",help="Restart with the cartridge in volatile SRAM")
    g.add_argument("--reload",action="store_true",help="Restart a loaded cartridge and refresh changed blocks")
    g.add_argument("--status",action="store_true")
    a=p.parse_args()
    if a.sram or a.reload:
        run(a.serial,a.wad,reload=a.reload)
    else:
        with connect(a.serial) as b:
            print(Console(b).scan())


if __name__=="__main__":
    main()
