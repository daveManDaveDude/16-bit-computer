"""Rebuild and verify the cartridge locally. Never connects to a board."""
import argparse
from pathlib import Path
import subprocess
import sys

from tools.fpga import ROOT,run
from tools.scanout import compile_model
from .rtl import tables
from .web import bundle


def check(*command):
    print("+",*command,flush=True)
    subprocess.run(command,cwd=ROOT,check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wad",type=Path,help="Path to the local shareware 1.9 IWAD")
    p.add_argument("--wsl",help="Linux distribution for Verilator on Windows")
    p.add_argument("--episode",action="store_true",help="Also play all nine maps with recorded inputs")
    p.add_argument("--software",action="store_true",help="Skip Icarus and Verilator")
    a=p.parse_args()
    wad=a.wad.resolve() if a.wad else None
    bundle(wad)
    check(sys.executable,"-m","unittest","tests.test_d16","-v")
    check("node","d16/gates.js")
    check("node","d16/skills.js")
    check("node","d16/playtest.js")
    if a.episode:
        check("node","d16/playtest.js","--episode")
    check("node","d16/app_test.js",*(["--episode"] if a.episode else []))
    if not a.software:
        from .lockstep import compare
        compare(a.wsl,a.episode)
        check("node","d16/raytest.js")
        for block in ("pad","rays"):
            image=f"build/d16/{block}.vvp"
            run(["iverilog","-g2012","-o",image,f"d16/{block}.v",f"d16/tb_{block}.v"])
            run(["vvp",image])
        # On a fresh checkout the standalone GPU runs before the system
        # test or synthesis has produced either projection lookup ROM.
        tables()
        check("node","d16/vectors.js")
        check(*compile_model(a.wsl,"d16_gpu","build/d16-test","../d16/test_gpu.cpp",
                             ["d16/draw.v","d16/rays.v","d16/gpu.v"]))
        check(sys.executable,"-m","d16.check","--audio",
              *(["--mode","all"] if a.episode else []),
              *(["--wsl",a.wsl] if a.wsl else []),*(["--wad",str(wad)] if wad else []))
    print("All requested D16 checks passed.")


if __name__=="__main__":
    main()
