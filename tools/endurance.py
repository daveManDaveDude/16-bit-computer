"""Replay all recorded input on independent CPU implementations, comparing exact state."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import struct
import subprocess
import time

from genesis.machine import Machine
from .board import word_hash
from .fpga import ROOT, BUILD, environment, run

# Big-endian words for Icarus $fread. Keep this layout in sync with the two
# independent consumers in tests/endurance.js and tests/endurance_tb.v.
FORMAT = struct.Struct(">4718H")
HEADER = 16


def state_vector(cpu, steps, upcoming):
    """Common frame boundary for game, keyboard and serial pointer replays."""
    header = [cpu.ticks,cpu.keys,cpu.input,upcoming,cpu.pc,cpu.a,cpu.x,cpu.sp,
              cpu.rp,cpu.sound,cpu.output,len(cpu.front),steps&65535,steps>>16,
              cpu.rom[cpu.pc],len(cpu.audio)]
    if len(header) != HEADER:
        raise AssertionError("Vector header changed")
    values = (header + cpu.ram + cpu.stack + cpu.returns +
              cpu.front + [0]*(510-len(cpu.front)) + cpu.audio + [0]*(32-len(cpu.audio)))
    return FORMAT.pack(*values)


def vectors(name, limit):
    cartridge = json.loads((BUILD / "game.json").read_text(encoding="utf-8"))
    cpu = Machine(cartridge["rom"])
    trace = json.loads((BUILD / (name+".json")).read_text(encoding="utf-8"))[:limit]
    if not trace or trace[0]["k"] != 0:
        raise ValueError("A replay starts at reset with neutral buttons")
    path = BUILD / f"{name}.frames"
    with path.open("wb") as f:
        for i, row in enumerate(trace):
            if row.get("ch"):
                cpu.input = ((cpu.input ^ 128) & 128) | row["ch"]
            steps = cpu.frame(row["k"])
            if cpu.halted or len(cpu.audio)>32 or len(cpu.front)%2:
                raise ValueError(f"Invalid frame {i+1}")
            fields = dict(pc=cpu.pc,a=cpu.a,x=cpu.x,sp=cpu.sp,rp=cpu.rp,
                          steps=cpu.steps&65535,ticks=cpu.ticks,ir=cpu.rom[cpu.pc])
            if any(row["cpu"][k] != v for k,v in fields.items()):
                raise ValueError(f"{name} {i+1} CPU differs from the recorded input fixture")
            if (word_hash(cpu.front), len(cpu.front)//2, steps) != tuple(
                    row["video"][k] for k in ("commands", "count", "cost")):
                raise ValueError(f"{name} {i+1} display list differs from the recorded input fixture")
            upcoming = trace[i+1]["k"] if i+1<len(trace) else 0
            f.write(state_vector(cpu, steps, upcoming))
    print(f"Python G16: {name}, {len(trace):,} frames, {cpu.steps:,} instructions", flush=True)
    return len(trace), cpu.steps


def replay(name, count, steps, timed=0):
    start = time.monotonic()
    env = environment()
    def check(command):
        subprocess.run(command, env=env, cwd=ROOT, check=True)
    # The normal simulations run continuously from reset. Additional delay
    # workers may each start at a verified frame boundary to shorten long runs.
    browser=["node", "tests/endurance.js", name, str(count), str(steps)]
    commands=[browser, ["vvp", "build/endurance.vvp", f"+FILE=build/{name}.frames",
                         f"+FRAMES={count}", f"+STEPS={steps}"]]
    workers=min(count,timed)
    for i in range(workers):
        commands.append(browser+[str(count*i//workers),str(count*(i+1)//workers)])
    with ThreadPoolExecutor(max_workers=len(commands)) as pool:
        jobs = [pool.submit(check, args) for args in commands]
        for job in jobs:
            job.result()
    print(f"PASS {name}: {count*4096:,} RAM words, {count*64:,} stack slots, "
          f"{count*57600:,} NAND pixels, full display and sound streams ({time.monotonic()-start:.1f} s)", flush=True)


def main(limit=None,timed=0):
    if not all((BUILD / path).is_file() for path in (
            "program.hex","game.json","fabric.json","config.vh","desktop.json","flight.json")):
        raise SystemExit("Generate the recordings with python -m tools.verify first.")
    run(["iverilog", "-g2012", "-s", "endurance_tb", "-o", "build/endurance.vvp",
         "rtl/cpu.v", "rtl/system.v", "tests/endurance_tb.v"])
    total = frames = 0
    for name in ("desktop", "flight"):
        count, steps = vectors(name, limit)
        replay(name, count, steps,timed)
        total += steps
        frames += count
    print(f"PASS {frames:,} display frames and {total:,} retirements", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, help="run only the first N frames of each recording")
    ap.add_argument("--timed",nargs="?",const=1,default=0,type=int,help="also check event-driven NANDs, optionally split across N processes")
    args=ap.parse_args()
    main(args.limit,args.timed)
