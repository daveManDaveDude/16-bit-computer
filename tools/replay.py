"""Run a deterministic input recording on a real G16. Always return to the title."""
import argparse
import json
import time

from .board import connect
from .fpga import BUILD


def compare(n, wanted, observed):
    for field, value in wanted.items():
        if value != observed[field]:
            raise AssertionError(f"Frame {n}, {field}: expected {value}, got {observed[field]}")


def replay(board, trace):
    # Keys are captured by the board at swap N, ready for frame N+1.
    # A complete scan of the displayed list takes one more refresh.
    if not trace or trace[0]["k"] != 0:
        raise ValueError("Recording must start at reset with neutral controls.")
    start = time.monotonic()
    ram_checks = pictures = steps = 0
    try:
        board.reset()
        for i, row in enumerate(trace):
            n = i + 1
            upcoming = trace[n]["k"] if n < len(trace) else 0
            if row.get("ch"):
                board.character(row["ch"])
            cpu = board.frame(upcoming)
            compare(n, row["cpu"], cpu)
            video = board.video()
            compare(n, dict(row["video"],keys=upcoming), video)
            steps += video["cost"]
            if i:
                # A delayed host read can see one extra refresh of the same page.
                if video["picture"] not in (trace[i-1]["picture"], row["picture"]):
                    raise AssertionError(f"Frame {n} unexpected scan digest {video}")
                pictures += 1
            for addr, val in row["ram"].items():
                compare(n, {addr:val}, {addr:board.read(int(addr))})
                ram_checks += 1
            if n % 300 == 0:
                print(f"{n:4}/{len(trace)} frames · {steps:,} instructions", flush=True)
        time.sleep(.024)
        compare(len(trace), {"picture":trace[-1]["picture"],"errors":0}, board.video())
        pictures += 1
    finally:
        board.reset(False)
    print(f"Matched {len(trace)} CPU and video snapshots, {steps:,} instructions, "
          f"{pictures} scan checks, {ram_checks} RAM reads in {time.monotonic()-start:.1f}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, help="stop after this many frames")
    ap.add_argument("--serial")
    ap.add_argument("--desktop", action="store_true", help="run the Beacon and BASIC recording")
    ap.add_argument("--load", action="store_true", help="load build/genesis.fs in SRAM first")
    args = ap.parse_args()
    manifest = json.loads((BUILD/"game.json").read_text(encoding="utf-8"))
    path = "desktop.json" if args.desktop else "flight.json"
    trace = json.loads((BUILD/path).read_text(encoding="utf-8"))
    with connect(args.serial, BUILD/"genesis.fs" if args.load else None) as board:
        if not args.load and board.read(manifest["symbols"]["task"][0]) != 0:
            raise RuntimeError("Return to the title before running a replay. It resets the game.")
        replay(board, trace[:args.limit])


if __name__ == "__main__":
    main()
