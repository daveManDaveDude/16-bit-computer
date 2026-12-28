"""Exercise the resident renderer across all nine maps without a board."""
import argparse
import subprocess
from pathlib import Path

from . import rtl
from .check import vectors
from tools.fpga import ROOT, run
from tools.scanout import compile_model


def graphics(wsl=None, wad=None, episode=False):
    vectors(wad)
    rtl.prepare()
    sources = {Path(path).name: path for path in rtl.GAME + rtl.PORTS + rtl.DOCK}
    for name in ("raytest", "vectors"):
        run(["node", f"d16/{name}.js", "--resident"])
    # Consume the same adapted modules and dual-port memories as synthesis.
    ray_test = "build/dock/rays.vvp"
    rays = [sources["limits.v"], sources["cache.v"], sources["rays.v"]]
    run(["iverilog", "-g2012", "-DRESIDENT", "-s", "tb_rays", "-o", ray_test, *rays, "d16/tb_rays.v"])
    run(["vvp", ray_test])
    command = compile_model(wsl, "d16_gpu", "build/dock-renderer", "../d16/test_gpu.cpp",
                            ["-CFLAGS", "-DRESIDENT", *rays, sources["draw.v"], sources["gpu.v"]])
    subprocess.run(command, cwd=ROOT, check=True)
    if episode:
        with subprocess.Popen(["node", "dock/episode.js", "--pixels"], cwd=ROOT,
                              stdout=subprocess.PIPE) as source:
            try:
                subprocess.run([*command, "--episode"], stdin=source.stdout, cwd=ROOT, check=True)
            finally:
                source.stdout.close()
            if source.wait():
                raise RuntimeError("Episode reference generator failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wsl")
    parser.add_argument("--wad")
    parser.add_argument("--episode", action="store_true", help="compare every pixel on the 11,088-step route")
    args = parser.parse_args()
    graphics(args.wsl, args.wad, args.episode)
