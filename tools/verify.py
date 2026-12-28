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
    ap.add_argument("--route",action="store_true",help="synthesize and route all Tang Nano 20K images")
    ap.add_argument("--full",action="store_true",help="bootstrap Forge and build the game on Verilog too")
    ap.add_argument("--endurance",action="store_true",help="replay all 3,797 frames with full state checks")
    ap.add_argument("--timed",nargs="?",const=1,default=0,type=int,help="also verify propagation delays on every instruction, optionally with N processes")
    ap.add_argument("--seed",type=int,default=2)
    args = ap.parse_args()
    check(sys.executable,"-m","tools.web")
    check(sys.executable,"-m","tools.bootstrap")
    for name in ("simulator","columns","rewind","desktop","pointer","gameplay","forge"):
        check("node",f"tests/{name}.js")
    check(sys.executable,"-m","tools.beacon_rtl",*(["--timed"] if args.timed else []))
    check(sys.executable,"-m","unittest","discover","-v")
    check(sys.executable,"-m","tools.endurance",*([] if args.endurance else ["--limit","6"]),
          *(["--timed",str(args.timed)] if args.timed else []))
    check(sys.executable,"-m","tools.forge_rtl",*(["--full","--cache-all"] if args.full else []))
    check(sys.executable,"-m","tools.prove")
    if args.route:
        build("genesis",args.seed)
        build("genesis-audio",args.seed)
        build("beacon",args.seed)
        build("station",args.seed)
        check(sys.executable,"-m","d16.rtl","--seed",str(args.seed))
    print("All requested checks passed.")


if __name__=="__main__":
    main()
