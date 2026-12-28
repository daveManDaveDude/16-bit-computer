"""End-to-end test with a serial NOR, SDRAM chip, HDMI receiver and UART."""
import argparse
import json
import subprocess
from tools.fpga import ROOT
from tools.scanout import compile_model
from . import WORK, media, rtl


def vectors(wad=None):
    _,cart = media.build(wad)
    (WORK/"logical.bin").write_bytes(media.unpack(cart))
    (WORK/"emblem.json").write_text(json.dumps(media.emblem()),encoding="ascii")
    subprocess.run(["node","dock/vectors.js"],check=True,cwd=ROOT)


def test(wsl=None, reuse=False, fault=False, second=False, rebuild=False, save=False, route=None, buttons=False):
    if route is not None:
        subprocess.run(["node","dock/episode.js","--screens"],check=True,cwd=ROOT)
    subprocess.run(["node","tests/effects.js"],check=True,cwd=ROOT)
    folder = "build/dock-box"
    cmd = (["wsl.exe","-d",wsl,"--"] if wsl else [])+[folder+"/Vscanout"]
    if not reuse:
        rtl.prepare()
        cmd = compile_model(wsl,"tb_dock",folder,"../dock/test.cpp",rtl.FLAGS+rtl.RTL+rtl.GAME+
                            rtl.PORTS+rtl.DOCK[:-1]+["tests/sdr_chip.v","dock/tb.v"])
    args = (["route",str(route)] if route else ["buttons"] if buttons else ["save"] if save else ["fault"] if fault
            else ["rebuild"] if rebuild else ["twice"] if second else [])
    subprocess.run(cmd+args,check=True,cwd=ROOT)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wsl")
    ap.add_argument("--wad")
    ap.add_argument("--reuse",action="store_true")
    ap.add_argument("--vectors",action="store_true")
    tests=ap.add_mutually_exclusive_group()
    tests.add_argument("--fault",action="store_true")
    tests.add_argument("--save-test",action="store_true",help="save an edit on the simulated flash chip after D16")
    tests.add_argument("--twice",action="store_true")
    tests.add_argument("--rebuild",action="store_true",help="include a third launch after reusing RAM in Forge")
    tests.add_argument("--buttons",action="store_true",help="hold both board buttons to return with UART idle")
    tests.add_argument("--route",type=int,metavar="N",help="check the first N episode frames in RTL, 1 to 11088")
    args=ap.parse_args()
    if args.route is not None and not 1<=args.route<=11088:
        ap.error("Provide a route length from 1 to 11088.")
    vectors(args.wad)
    if not args.vectors:
        test(args.wsl,args.reuse,args.fault,args.twice,args.rebuild,args.save_test,args.route,args.buttons)
