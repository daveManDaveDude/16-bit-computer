"""Check the G16 through the 720p video link with real page timings and Verilator."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from .fpga import BUILD, ROOT, environment


def compile_test(wsl):
    env = environment()
    prefix = []
    options = []
    if os.name == "nt":
        if not wsl:
            raise SystemExit("Specify --wsl with the name of an installed Linux distribution with g++ and make.")
        prefix = ["wsl.exe", "-d", wsl, "--"]
        root = Path(env["YOSYSHQ_ROOT"]) / "share/verilator"
        env["VERILATOR_ROOT"] = str(root)
        # Generate with the local Windows OSS CAD Suite, compile using
        # Linux make. Rebuild all objects instead of importing DOS paths
        # as Makefile dependencies.
        mount = subprocess.check_output(prefix + ["wslpath", "-a", root.as_posix()],
                                        text=True, cwd=ROOT).strip()
        options = ["-B", "DEPS=", "VERILATOR_ROOT=" + mount]
        tool = "verilator_bin.exe"
    else:
        tool = "verilator"

    def build(command, log):
        with (BUILD / log).open("wb") as out:
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)
        if result.returncode:
            print((BUILD / log).read_text(encoding="utf-8", errors="replace")[-3000:])
            raise SystemExit(f"{command[0]} failed. See build/{log}")

    print("Building the digital link test with Verilator", flush=True)
    build([tool, "--cc", "--top-module", "scanout", "--Mdir", "build/scanout",
           "--prefix", "Vscanout", "-Wno-fatal", "--exe", "../../tests/scanout.cpp",
           "rtl/cpu.v", "rtl/system.v", "rtl/video.v", "rtl/display.v", "rtl/phy.v",
           "tests/scanout.v"], "scanout-verilator.log")
    build(prefix + ["make", "-C", "build/scanout", "-f", "Vscanout.mk", "-j", "3",
                    *options, "OPT_FAST=-O3", "Vscanout"], "scanout-build.log")
    return prefix + ["build/scanout/Vscanout"]


def producer(name, count):
    return ["node", "tests/scanout.js", name, str(count)]


def challenge(receiver):
    # Corrupt two copies of the FIRST frame outside the simulations. The
    # injected changes never touch the source recordings or the cartridge.
    original = subprocess.check_output(producer("flight", 1), cwd=ROOT)
    for offset, reason in [(34, "A (got"), (-2, "TMDS data or polarity")]:
        data = bytearray(original)
        data[offset] ^= 1
        result = subprocess.run([*receiver, "1"], cwd=ROOT, input=data, capture_output=True,
                                timeout=60)
        if not result.returncode or reason.encode() not in result.stderr:
            raise AssertionError(f"Corruption at {offset} not detected as expected. {result.stderr!r}")
    print("PASS rejected a wrong accumulator and a one-bit change to the last visible pixel", flush=True)


def check(receiver, name, limit):
    rows = json.loads((BUILD / f"{name}.json").read_text(encoding="utf-8"))[:limit]
    count = len(rows)
    print(f"Checking {name}, {count} frames from reset", flush=True)
    start = time.monotonic()
    # One pipe keeps more than a gigabyte of expected values off disk.
    with subprocess.Popen(producer(name, count), cwd=ROOT, stdout=subprocess.PIPE) as vectors:
        try:
            subprocess.run([*receiver, str(count)], cwd=ROOT, stdin=vectors.stdout, check=True)
        finally:
            vectors.stdout.close()
        if vectors.wait():
            raise RuntimeError("Reference generator failed")
    print(f"Completed {name} in {time.monotonic()-start:.1f} s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wsl", metavar="DISTRO", help="Windows WSL distribution containing make, g++ and Python 3")
    length = ap.add_mutually_exclusive_group()
    length.add_argument("--full", action="store_true", help="check every recorded frame")
    length.add_argument("--limit", type=int, default=6, help="frames of each recording to check (default 6)")
    args = ap.parse_args()
    if args.limit <= 0:
        ap.error("Frame limit must be positive")
    for f in ("flight.json", "desktop.json", "game.json", "fabric.json", "program.hex", "config.vh"):
        if not (BUILD / f).is_file():
            raise SystemExit("Run python -m tools.verify first to generate the cartridge and recordings.")
    receiver = compile_test(args.wsl)
    challenge(receiver)
    for name in ("desktop", "flight"):
        check(receiver, name, None if args.full else args.limit)


if __name__ == "__main__":
    main()
