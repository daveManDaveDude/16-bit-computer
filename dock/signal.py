"""Compare the live serializer input against an independent HDMI blanking model.

Read-only by default. Silence in the application is needed for a comparison
of the audio packet bytes. RGB, game inputs and the CPU continue undisturbed.
"""
import argparse
import json
import time

from tools.board import connect
from tools.hdmi import signatures
from . import WORK, board
from .controls import REVISION

MODES={"normal":0x8e,"late":0x86,"paired":0x8f,"video":0x80}


def select(probe,page):
    # ADxx/AExx are document addresses on Beacon. The supervisor routes
    # 5Dxx/5Exx to the video peripheral instead, leaving all file reads pure.
    probe.scan(0x5e00|page)
    return board.status(probe).meter&255


def sample(probe):
    mode=select(probe,1)
    return mode,sum(select(probe,2+i)<<(8*i) for i in range(4))


def inspect(probe,request=None,count=0):
    if probe.ask(0x5004)[5:]!=REVISION:
        raise OSError("Select the resident configuration first.")
    if request is not None and request not in MODES.values():
        raise ValueError("Unknown HDMI test mode")
    try:
        if (select(probe,6),select(probe,7))!=(0xd6,0x29):
            raise OSError("This build does not expose the HDMI analyser.")
        if request is not None:
            probe.scan(0x5d00|request)
            time.sleep(.1)
        mode,first=sample(probe)
        if request is not None and request!=mode:
            raise OSError(f"HDMI mode is {mode:02X}, expected {request:02X}")
        print(f"HDMI {mode:02X}, blanking {first:08X}",board.field(probe),flush=True)
        if count:
            expected=set(signatures(mode))
            observed=set()
            unmatched=0
            for i in range(count):
                current,signature=sample(probe)
                if mode!=current:
                    raise OSError("Mode changed during measurement")
                observed.add(signature)
                unmatched+=signature not in expected
                if observed==expected and not unmatched:
                    break
                time.sleep(.005+.004*(i%3))
            print(f"{len(observed&expected)} of {len(expected)} expected silent frames. "
                  f"{unmatched} of {i+1} samples outside the silent set.")
            if observed!=expected:
                raise OSError("Leave sound effects idle and check the link again.")
        return mode
    finally:
        probe.scan(0x5e00)


def opening(probe, expected, count=420):
    """Observe the two sides of the 4x scaler on a fresh, untouched game."""
    if not board.status(probe).playing:
        raise OSError("Launch D16 and leave the opening view untouched.")
    seen=set()
    ticks=set()
    scans=set(expected.values())
    for i in range(count):
        row=board.field(probe)
        tag,screen=row["signature"],row["screen"]
        if tag not in expected:
            raise OSError(f"Unrecognised game frame {tag:08X}. Start D16 without moving.")
        if screen not in scans:
            raise OSError(f"Unexpected 720p picture {screen:08X} at game tick {row['ticks']}.")
        # The last completed scan can predate the most recent game frame.
        if screen==expected[tag]:
            seen.add(tag)
        ticks.add(row["ticks"])
        time.sleep(.009)
    if seen!=set(expected) or not board.status(probe).playing:
        raise OSError("Did not see all opening pictures in both the GPU and scanout.")
    print(f"Matched {len(seen)} opening views at 320x180 and 1280x720 "
          f"across {len(ticks)} game ticks and {count} samples.")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    ap.add_argument("--mode",choices=MODES,help="change only the live transport until reconfiguration")
    ap.add_argument("--quiet",action="store_true",help="compare blanking and silent audio packets")
    ap.add_argument("--opening",action="store_true",help="compare idle game scanout against dock.check vectors")
    ap.add_argument("--samples",type=int,help="number of opening picture observations (default 420)")
    args=ap.parse_args()
    if args.samples is not None and (not args.opening or args.samples<6):
        ap.error("--samples requires --opening and at least six observations")
    if args.opening:
        oracle=WORK/"opening.json"
        if not oracle.exists():
            ap.error("Run python -m dock.check --vectors with your local WAD first.")
        expected={int(k):v for k,v in json.loads(oracle.read_bytes()).items()}
    with connect(args.serial) as target:
        inspect(target,MODES.get(args.mode),80 if args.quiet else 0)
        if args.opening:
            opening(target,expected,args.samples or 420)
