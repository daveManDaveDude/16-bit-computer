"""Direct Genesis debugger for a Tang Nano 20K with the stock Windows driver."""
import argparse
from contextlib import contextmanager
import time

from .tang import Link, Tap
from .fpga import BUILD


def word_hash(words):
    h=0
    for w in words[:510]:
        h = ((h << 3 | h >> 13) & 65535) ^ w
    return h


class Board:
    def __init__(self, tap):
        self.tap = tap

    def scan(self, command=0):
        raw = self.tap.user(command, 16)
        if raw >> 112 != 0x4716:
            raise OSError(f"No G16 debug signature ({raw:032x}). Load genesis.fs first.")
        return [(raw >> (i*16)) & 65535 for i in range(7)]

    def ask(self, command):
        self.scan(command)
        return self.scan()

    def cpu(self):
        pc,a,x,ir,steps,flags,ticks = self.ask(0x5000)
        return dict(pc=pc, a=a, x=x, ir=ir, steps=steps, sp=flags & 31,
                    rp=(flags>>5)&31, phase=(flags>>10)&3, errors=flags>>13,
                    hold=(flags>>12)&1, ticks=ticks)

    def video(self):
        flags,info,refresh,picture,commands,cost,ticks = self.ask(0x5001)
        return dict(errors=flags>>13, keys=info&255, count=info>>8, refresh=refresh,
                    picture=picture, commands=commands, cost=cost, ticks=ticks)

    def read(self, address):
        value,echo,*_ = self.ask(0x4000 | (address & 4095))
        if echo != address:
            raise OSError(f"Address mismatch, sent {address}, got {echo}")
        return value

    def keys(self, mask):
        self.scan(0x1000 | (mask & 255))

    def character(self, code):
        self.scan(0x3000 | (code & 127))

    def ports(self):
        pins, controls, keys, event, port, flags, ticks = self.ask(0x5003)
        return dict(locked=bool(pins&4), controls=controls, keys=keys, event=event>>8,
                    effect=event&255, port=port, errors=flags>>13, ticks=ticks,
                    hdmi_audio=bool(pins&0x8000), samples=(pins>>4)&255, level=(pins>>12)&7)

    def inputs(self):
        queued,aux,keys,bad,good,revision,tag=self.ask(0x5004)
        if (tag,revision)!=(0x534c,0x4701):
            raise OSError("Load the current Genesis image first. This board lacks the serial input port.")
        point=(keys>>8)|(aux&0xff00)
        return dict(accepted=good,rejected=bad,queued=queued,keys=keys&255,
                    char=aux&255,pointer=((point-1)%320,(point-1)//320) if point else None)

    def control(self, mode):
        self.scan(0x2000 | mode)

    def wait_hold(self, timeout=1.0):
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            cpu = self.cpu()
            if cpu["hold"] and cpu["phase"]==2:
                return cpu
            if cpu["errors"]:
                raise OSError(f"Hardware status {cpu}")
        raise TimeoutError(f"Timed out waiting for CPU {cpu}")

    def reset(self, hold=True):
        self.control(4 if hold else 5)
        time.sleep(.012)
        if hold:
            return self.wait_hold()

    def frame(self, keys):
        self.keys(keys)
        self.control(3)
        return self.wait_hold()

    def step(self):
        self.control(2)
        return self.wait_hold()


@contextmanager
def connect(serial=None, program=None, *, wait_startup=False):
    with Link("A",serial) as link:
        tap = Tap(link)
        if program:
            tap.load(program)
            time.sleep(.2)
        else:
            tap.probe()
            if wait_startup:
                # The USB debugger can enumerate before flash configuration finishes.
                tap.wait_status(0x208f,0x2000,timeout=10,interval=.1)
        tap.select_user()
        try:
            board = Board(tap)
            board.scan()
            yield board
        finally:
            tap.instruction(2)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    loader=ap.add_mutually_exclusive_group()
    loader.add_argument("--load",action="store_true",help="configure SRAM from build/genesis.fs")
    loader.add_argument("--load-audio",action="store_true",help="load the TV build and enable HDMI game sound")
    ap.add_argument("--reset",action="store_true", help="reboot cartridge")
    ap.add_argument("--frames",type=int,default=0,help="step from reset, then resume")
    args=ap.parse_args()
    image="genesis-audio.fs" if args.load_audio else "genesis.fs"
    with connect(args.serial, BUILD / image if args.load or args.load_audio else None) as board:
        if args.load_audio:
            from .hdmi import enable_game_audio
            enable_game_audio(board)
        print("CPU",board.cpu())
        print("Video",board.video())
        print("Ports",board.ports())
        if args.frames:
            try:
                print("Reset",board.reset())
                for i in range(args.frames):
                    print("Frame",board.frame(4 if i in (0,2,3) else 0))
                    time.sleep(.024)
                    print("Video",board.video())
            finally:
                board.reset(False)
        elif args.reset:
            board.reset(False)


if __name__ == "__main__":
    main()
