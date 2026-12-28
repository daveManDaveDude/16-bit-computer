"""Opt-in hardware replay with frame-by-frame scanout checks.

Start at a saved, idle Beacon desktop. Input travels only on UART B.
The JTAG side reads counters and checksums and never advances the game.
"""
import argparse
import time

from d16.board import report
from tools.board import connect
from tools.tang import Link
from . import WORK, board, controls


def recording(count):
    data = WORK/"screens.txt"
    if not data.is_file():
        raise ValueError("Run node dock/episode.js --screens before this test.")
    frames = [list(map(int, line.split())) for line in data.read_text().splitlines()]
    if len(frames) != 11088 or not 1 <= count <= len(frames):
        raise ValueError("Choose a replay length of 1 through 11088 frames.")
    packets = [report(keys, dx) for keys, dx, *_ in frames[:count]]
    return frames[:count], packets


def tick(target, previous):
    until = time.monotonic() + 1.0
    last = None
    while time.monotonic() < until:
        p = board.field(target)
        if p["flags"] >> 13:
            raise OSError(f"Video or memory fault at game tick {p['ticks']}")
        if p["ticks"] != previous:
            if p["ticks"] != ((previous+1) & 65535):
                raise OSError(f"PC missed an input slot after game tick {previous}")
            # Keep the final sample of the previous game tick. At 60 Hz
            # the TV can finish a new scan while Windows is descheduled.
            return dict(p, before=last)
        last = p
        time.sleep(.002)
    raise OSError(f"Game stopped after tick {previous}")


def compare(frames, step, row):
    # Inputs sent just after SHOW are latched at the following SHOW.
    # The next frame uses them. The scan that just finished at the swap
    # still shows the previously completed image.
    for name, delay, column in (("signature", 2, 2), ("screen", 3, 3)):
        index = step-delay
        if 0 <= index < len(frames):
            expected = frames[index][column]
            actual = row[name]
            if actual != expected:
                # The same game picture can be scanned more than once.
                # Only use the previous observation if it independently
                # proves BOTH checksums at the right tick and the newer
                # scan also matches its reference. Never skip a frame.
                before = row.get("before")
                if (name == "screen" and before and index+1 < len(frames)
                        and (before["ticks"]+1) % 65536 == row["ticks"]
                        and before["signature"] == frames[index][2]
                        and before["screen"] == expected
                        and actual == frames[index+1][3]):
                    return True
                raise OSError(f"Frame {index+1} {name} {actual:08X}, expected {expected:08X}")
    return False


def play(uart, target, frames, packets):
    if controls.identify(uart, .5) != controls.DESK:
        raise OSError("Start with Beacon at the desktop.")
    pad = controls.Bridge(uart, controls.DESK)
    pad.press("F4")
    pad.release("F4")
    deadline = time.monotonic() + 12
    while pad.mode != controls.GAME or not board.field(target)["ticks"]:
        if time.monotonic() > deadline:
            raise OSError("D16 did not launch.")
        now = time.monotonic()
        pad.status(now)
        if pad.mode == controls.DESK:
            pad.pump(now)
        time.sleep(.005)
    previous = board.field(target)["ticks"]
    start = time.monotonic()
    activity = 0
    late = 0
    clocks = []
    first = target.ask(0x5004)
    neutral = report()
    for i in range(len(frames)+3):
        row = tick(target, previous)
        previous = row["ticks"]
        uart.write(packets[i] if i < len(packets) else neutral)
        earlier = compare(frames, i, row)
        late += int(earlier)
        uart.read()
        if i >= 3:
            cost = target.ask(0x5006)
            clocks.append((cost[0] | cost[1] << 16) >> 8)
            if (i-2) % 100 == 0 or i-2 == len(frames):
                activity = row["events"]
                scan = row["before"] if earlier else row
                print(f"{i-2} frames through level {frames[i-3][4]}, screen {scan['screen']:08X}, "
                      f"{activity} sound events", flush=True)
    last = target.ask(0x5004)
    if last[3] != first[3] or (last[4]-first[4]) % 65536 < len(packets):
        raise OSError("Tang did not accept all input reports.")
    if len(frames) >= 100 and not activity:
        raise OSError("No sound events.")
    print(f"PASS {len(frames)} game and 720p signatures in {time.monotonic()-start:.2f} s, "
          f"{min(clocks):,} to {max(clocks):,} work clocks, {late} pre-swap samples.", flush=True)


def replay(serial=None, count=603):
    frames, packets = recording(count)
    with Link("B", serial) as uart, connect(uart.serial) as target:
        board.safe_to_restart(target)
        files = board.snapshot(target)
        editor = board.editor_copy(target)
        ticket = board.status(target).ticket
        try:
            play(uart, target, frames, packets)
        finally:
            if board.status(target).playing:
                uart.write(controls.RETURN)
                board.wait_home(target)
        board.safe_to_restart(target)
        if (board.snapshot(target) != files or board.editor_copy(target) != editor
                or board.status(target).ticket != ticket):
            raise OSError("Returning from D16 changed the desktop or files.")
        print("PASS F12 restored the desktop, editor and files.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", required=True, help="take control of a saved desktop")
    ap.add_argument("--serial")
    ap.add_argument("--frames", type=int, default=603)
    args = ap.parse_args()
    replay(args.serial, args.frames)
