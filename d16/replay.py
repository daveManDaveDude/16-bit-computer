"""Play a control recording through the physical USB keyboard port.

One tick from the Tang clocks one input report. Reads from the independent
debug channel do not advance the machine. No pictures go to the board.
"""
import argparse
import json
import subprocess
import time
from .assets import WORK,ROOT
from .board import Console, report
from tools.tang import Link,usb_pair
from tools.board import connect


def tick(uart):
    limit=time.monotonic()+.5
    while time.monotonic()<limit:
        packet=uart.read()
        if packet:
            if len(packet)!=1:
                raise RuntimeError(f"PC missed {len(packet)-1} display ticks")
            return packet[0]
        time.sleep(.001)
    raise TimeoutError("No game ticks received from the Tang")


def playback(serial,frames,*,reset=True,episode=False):
    record=[]
    dest=WORK/("episode-board.json" if episode else "replay.json")
    stats=json.loads((WORK/"program.json").read_text())["symbols"]
    with Link("B",serial) as pad,connect(serial) as board:
        d=Console(board)
        before=d.scan()
        if not before.online or not before.healthy:
            raise OSError(f"Cartridge is not ready. {before}")
        def get(k):
            return d.inspect(stats[k][0])
        if get("level")!=1 or get("skill")!=2 or get("prev") or get("paused") or get("muted"):
            raise OSError("Replay requires a fresh, unpaused game at the default skill with sound. Use --reload.")
        pad.write(report())
        time.sleep(.12)
        pad.read()
        start=time.monotonic()
        first=None
        mismatches=0
        try:
            for i in range(len(frames)+2):
                current=tick(pad)
                if first is None:
                    first=current
                if current!=((first+i)&255):
                    raise RuntimeError(f"Missed tick at {i}. Got {current}, expected {(first+i)&255}")
                if i<len(frames):
                    frame=frames[i]
                    pad.write(report(frame["keys"],frame["mouse"]))
                else:
                    pad.write(report())
                if i>=2:
                    expected=frames[i-2]
                    status=d.scan()
                    if (status.frames-1)&255!=current or not status.healthy:
                        raise RuntimeError(f"Out of sync at {i}. {status}")
                    record.append([status.frames,status.picture,expected["signature"],status.cost,
                                   status.accepted,status.rejected,status.events])
                    if status.picture!=expected["signature"]:
                        mismatches+=1
                        if mismatches<=5:
                            print(f"Frame {i-1} got {status.picture:08x} expected {expected['signature']:08x}",flush=True)
                    if i%100==1 or i>=3 and frames[i-3]["level"]!=expected["level"]:
                        print(f"{i-1} frames, E1M{expected['level']}, {status.picture:08x}, {status.cost:,} work clocks, {mismatches} differences",flush=True)
        finally:
            pad.write(report())
            dest.write_text(json.dumps(record))
        duration=time.monotonic()-start
        state={k:get(k) for k in ("level","health","ammo","kills","bosses","inter")}
        print(f"Tang end state {state}. {len(record)/duration:.2f} fps over {duration:.1f} s.")
        bad=sum(r[1]!=r[2] for r in record)
        ok=all(state[k]==frames[-1][k] for k in ("level","health","ammo","kills"))
        if episode:
            ok=ok and not state["bosses"] and state["inter"]>0
        if reset:
            pad.write(report(warp=1))
            time.sleep(.22)
            pad.write(report())
            if episode and get("skill")==1:
                # Restore the normal skill with exactly the same menu keys a
                # player would use. No write to the running CPU's RAM.
                pad.read()
                for key in (4096,2,0,2,8,128,0,0,0):
                    tick(pad)
                    pad.write(report(key))
            if get("level")!=1 or get("skill")!=2 or get("paused"):
                raise RuntimeError("Failed to return to Hangar")
        if bad or not ok:
            raise RuntimeError(f"State matches: {ok}, {bad} picture signatures differ. See {dest.name}")
        if record[-1][5]!=before.rejected:
            raise RuntimeError("UART rejected input during playback")
        print(f"PASS. {len(record)} consecutive pictures, no dropped input reports.")
    return record


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial")
    p.add_argument("--stay",action="store_true",help="Leave the cartridge at the end of the recording")
    p.add_argument("--episode",action="store_true",help="Run all nine maps including the secret exit")
    a=p.parse_args()
    subprocess.run(["node","d16/playtest.js"]+(["--episode"] if a.episode else []),check=True,cwd=ROOT)
    file=WORK/("episode.json" if a.episode else "playtest.json")
    playback(usb_pair(a.serial),json.loads(file.read_text()),reset=not a.stay,episode=a.episode)
