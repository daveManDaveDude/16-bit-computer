"""Check the G16 through the 720p video link with real page timings and Verilator."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from .fpga import BUILD, ROOT, environment


def compile_model(wsl,top,directory,driver,sources):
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
            result = subprocess.run(command, cwd=ROOT, env=env, input=b'', stdout=out, stderr=subprocess.STDOUT)
        if result.returncode:
            print((BUILD / log).read_text(encoding="utf-8", errors="replace")[-3000:])
            raise SystemExit(f"{command[0]} failed. See build/{log}")

    print("Building the digital link test with Verilator", flush=True)
    build([tool,"--cc","--top-module",top,"--Mdir",directory,
           "--prefix","Vscanout","-Wno-fatal","--exe","../../tests/"+driver,
           *sources],top+"-verilator.log")
    build(prefix + ["make","-C",directory,"-f","Vscanout.mk","-j","3",
                    *options,"OPT_FAST=-O3","Vscanout"],top+"-build.log")
    return prefix+[directory+"/Vscanout"]


def compile_test(wsl,profile=None):
    directory="build/scanout-audio" if profile else "build/scanout"
    extra=["-DGENESIS_AUDIO","-CFLAGS","-DCHECK_AUDIO","rtl/av.v","rtl/effects.v"] if profile else []
    receiver=compile_model(wsl,"scanout",directory,"scanout.cpp",[
        *extra,"rtl/cpu.v","rtl/system.v","rtl/video.v","rtl/display.v","rtl/phy.v","tests/scanout.v"])
    args=[]
    if profile:
        from .hdmi import PROFILES
        subprocess.run(["node","tests/effects.js"],cwd=ROOT,check=True)
        args=[str(PROFILES[profile])]
    return receiver+args


def producer(name, count):
    return ["node", "tests/scanout.js", name, str(count)]


def challenge(receiver, audio=False):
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
    if audio:
        for variant,reason in [("1",b"HDMI packet BCH"),("2",b"HDMI audio or metadata low")]:
            result = subprocess.run([*receiver, "1", variant], cwd=ROOT, input=original,
                                    capture_output=True, timeout=60)
            if not result.returncode or reason not in result.stderr:
                raise AssertionError(f"Audio corruption not detected as expected. {result.stderr!r}")
        print("PASS rejected a flipped audio subpacket bit and a wrong PCM value",flush=True)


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
    ap.add_argument("--audio",nargs="?",const="compact",choices=["compact","paired","late","early","original"],
                    help="decode live HDMI packets and check stereo PCM against every game sound")
    length = ap.add_mutually_exclusive_group()
    length.add_argument("--full", action="store_true", help="check every recorded frame")
    length.add_argument("--limit", type=int, default=6, help="frames of each recording to check (default 6)")
    args = ap.parse_args()
    if args.limit <= 0:
        ap.error("Frame limit must be positive")
    for f in ("flight.json", "desktop.json", "game.json", "fabric.json", "program.hex", "config.vh"):
        if not (BUILD / f).is_file():
            raise SystemExit("Run python -m tools.verify first to generate the cartridge and recordings.")
    receiver = compile_test(args.wsl,args.audio)
    challenge(receiver,bool(args.audio))
    for name in ("desktop", "flight"):
        check(receiver, name, None if args.full else args.limit)


if __name__ == "__main__":
    main()
