"""Opt-in Tang test. Operate the live desktop through the normal input bridge.

JTAG is used as a logic analyser only. No bitstream, program, file or clock
is sent. This needs an idle desktop and the vectors from dock.check.
"""
import argparse
import json
import time

from tools.board import connect
from tools.tang import Link
from . import board, controls, WORK


def require(condition, reason):
    if not condition:
        raise OSError(reason)


def exercise(serial=None, repeats=2):
    names = json.loads((WORK/"game.json").read_bytes())["symbols"]
    first = int((WORK/"test.txt").read_text().split()[10])
    with Link("B",serial) as uart, connect(uart.serial,wait_startup=True) as target:
        board.safe_to_restart(target)
        files = board.snapshot(target)
        editor = board.editor_copy(target)
        info = board.status(target)
        print("Initial",info,board.field(target),flush=True)
        require(controls.identify(uart,.5)==controls.DESK,"Expected desktop heartbeat")
        pad = controls.Bridge(uart,controls.DESK)
        now = time.monotonic

        def cycle():
            t = now()
            pad.status(t)
            pad.pump(t)
            time.sleep(.008)

        def run(seconds):
            end = now()+seconds
            while now()<end:
                cycle()

        def tap(key):
            pad.press(key)
            cycle()
            pad.release(key)

        def until(predicate,reason,timeout=2):
            end = now()+timeout
            while not predicate():
                if now()>end:
                    raise OSError(f"{reason}. {board.status(target)} {board.field(target)}")
                cycle()

        def read(name):
            return target.read(names[name][0])

        run(.12)
        for i in range(repeats):
            pad.desk.point = (1110,673)
            run(.09)
            start = now()
            tap("F4" if i%2 else "mouse1")
            busy = False
            while pad.mode != controls.GAME:
                cycle()
                busy |= pad.mode == controls.LOADING
                if now()-start > 10:
                    raise OSError(f"Launch failed. {board.status(target)}")
            until(lambda:board.field(target)["ticks"]>0,"Game did not draw")
            frame = board.field(target)
            status = board.status(target)
            require(status.playing and not status.damaged and not status.errors,str(status))
            require(frame["signature"]==first,f"Opening frame mismatch {frame} vs {first:08x}")
            print(f"Launch {i+1} after {now()-start:.3f} s, loading report {busy}, "
                  f"frame {frame['signature']:08x}, monitor {status.meter:03x}",flush=True)
            require(read("level")==1 and not read("saved"),"Expected a fresh game")
            pad.game.turn = 13
            tap("mouse1")
            until(lambda:board.field(target)["events"]>frame["events"],"No firing sound")
            run(.12)
            tap("F6")
            until(lambda:read("saved"),"No quicksave")
            run(.12)
            tap("Tab")
            until(lambda:read("chart"),"No map")
            tap("F9")
            until(lambda:not read("chart"),"No quickload")
            run(.18)
            report = target.ask(0x5004)
            current = board.field(target)
            require(report[4] and not report[3] and not board.status(target).errors,
                    f"Bad UART or video status {report}")
            print(f"Passed fire, save, map and restore. {report[4]} accepted, {report[3]} rejected. "
                  f"{current['events']} sound events.",flush=True)
            if i%2:
                tap("F12")
            else:
                tap("p")
                until(lambda:read("paused"),"No menu")
                run(.10)
                tap("up")
                until(lambda:read("menurow")==3,"Exit item not selected")
                run(.10)
                tap("return")
            until(lambda:pad.mode==controls.DESK and board.status(target).home,"Could not resume desktop")
            run(.22)
            board.safe_to_restart(target)
            require(board.status(target).ticket==info.ticket,"Unexpected flash activity")
            print("PASS","F12" if i%2 else "Back to Beacon","returned to desktop",flush=True)
        pad.release_all()
        require(board.snapshot(target)==files and board.editor_copy(target)==editor,
                "Saved files, preferences or editor buffer changed")
        print("Verified files, preferences, editor and flash ticket. No disk service.")


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    ap.add_argument("--run",action="store_true",required=True,help="operate the running desktop and return")
    ap.add_argument("--repeats",type=int,default=2,choices=range(1,21))
    args = ap.parse_args()
    exercise(args.serial,args.repeats)
