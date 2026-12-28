"""Start a fresh volatile game from Beacon or reconnect to the running game."""
import argparse
from pathlib import Path

from tools.board import connect
from tools.tang import read_fs,usb_pair
from .board import Console,hardware,run,usercode
from .controls import attach


def play(serial=None,wad=None):
    serial=usb_pair(serial)
    with connect(serial,wait_startup=True) as board:
        # A newer package on disk must not displace a game already in RAM.
        # First check the short Genesis marker, then validate the full scan.
        revision=board.ask(0x5004)[5:]
        resident=revision==[0x4704,0x534c]
        cart=revision[-1]==0xd016
        resume=cart and Console(board).scan().online
        same=cart and not resume and usercode(board)==read_fs(hardware())[1]
    if resident:
        from dock.controls import attach as controls
        print("D16 is already on the Tang. Press F4 in Beacon to play or F12 in game to return.",flush=True)
        controls(serial,required=True)
        return
    if resume:
        print("Resuming the D16 game on the Tang. The current session stays in RAM.",flush=True)
    else:
        print("Starting D16 in temporary RAM. Power off to return to Beacon.",flush=True)
        run(serial,wad,reload=same)
    attach(serial)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wad",nargs="?",type=Path)
    p.add_argument("--serial")
    a=p.parse_args()
    try:
        play(a.serial,a.wad)
    except (OSError,ValueError) as e:
        raise SystemExit(f"D16. {e}")
