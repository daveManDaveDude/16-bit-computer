"""Build the cartridge, run all software and logic tests, optionally route the board."""
import argparse
import subprocess
import sys

from .fpga import ROOT, build


def check(*command):
    print("+",*command,flush=True)
    subprocess.run(command,cwd=ROOT,check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--route",action="store_true",help="also synthesize and route for the Tang Nano 20K")
    ap.add_argument("--seed",type=int,default=2)
    args = ap.parse_args()
    check(sys.executable,"-m","tools.web")
    for name in ("simulator","desktop","gameplay"):
        check("node",f"tests/{name}.js")
    check(sys.executable,"-m","unittest","discover","-v")
    check(sys.executable,"-m","tools.prove")
    if args.route:
        build("genesis",args.seed)
    print("All requested checks passed.")


if __name__=="__main__":
    main()
