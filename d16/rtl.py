"""Build a media-independent G16 cartridge bitstream for the Tang Nano 20K."""
from pathlib import Path
import argparse
import hashlib
import json
import math
from tools.fpga import ROOT, run, place_data_outputs, transmitter_reset, verify_clocks
from .assets import WORK


def tables():
    WORK.mkdir(parents=True,exist_ok=True)
    def table(name,values):
        (WORK/(name+".hex")).write_text("".join(f"{v:x}\n" for v in values))
    table("horizon", [round(math.atan((i-159.5)/160)*1024/math.tau)&511 for i in range(320)]+[0]*192)
    table("reciprocal", [round(81920/abs(147-2*i)) for i in range(148)]+[0]*108)

RTL=["rtl/"+n+".v" for n in ("video","phy","serial","probe","cpu","av")]
DEVICE=["d16/"+n+".v" for n in ("rays","draw","gpu","core","beam","pcm","pad","loader","memory","system")]
SOURCES=RTL+DEVICE+["d16/top.v"]
INPUTS=SOURCES+["d16/timing.sdc","rtl/tang.cst","scripts/beacon-clocks.py",
    "scripts/beacon_hdmi.py","tools/fpga.py","d16/hclk.py","d16/audit.py","d16/rtl.py"]


def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()


def synth():
    tables()
    inputs={path:sha(path) for path in INPUTS}
    run(["yosys","-p","read_verilog -sv -DGENESIS_AUDIO "+" ".join(SOURCES)+
         "; synth_gowin -top top -json build/d16/cart.json"],"d16/synth.log")
    circuit=json.loads((WORK/"cart.json").read_bytes())
    module=circuit["modules"]["top"]
    module["cells"]["clocks.divider"]["attributes"]["BEL"]="X28Y54/CLKDIV_HCLK1_SECT0"
    transmitter_reset(module)["attributes"]["BEL"]="X33Y37/DFF0"
    place_data_outputs(module)
    (WORK/"cart.json").write_text(json.dumps(circuit),encoding="ascii")
    (WORK/"inputs.json").write_text(json.dumps(inputs))


def route(seed=2,shared=False):
    from scripts.beacon_hdmi import direct_clock
    from . import hclk
    inputs=json.loads((WORK/"inputs.json").read_bytes())
    run(["nextpnr-himbaechel","--json","build/d16/cart.json","--write","build/d16/layout.json",
         "--device","GW2AR-LV18QN88C8/I7","--vopt","family=GW2A-18C","--vopt","cst=rtl/tang.cst",
         "--freq","74.25","--seed",str(seed),"--sdc","d16/timing.sdc",
         "--pre-place","scripts/beacon-clocks.py","--pre-route","scripts/beacon_hdmi.py",
         "--report","build/d16/timing.json"],"d16/route.log")
    layout=json.loads((WORK/"layout.json").read_bytes())
    direct_clock(layout["modules"]["top"])
    ref=WORK/("direct.json" if shared else "routed.json")
    ref.write_text(json.dumps(layout),encoding="ascii")
    verify_clocks(ref)
    if shared:
        run(["nextpnr-himbaechel","--device","GW2AR-LV18QN88C8/I7","--vopt","family=GW2A-18C",
             "--run","d16/hclk.py"])
        hclk.connect(layout["modules"]["top"])
        final=WORK/"routed.json"
        final.write_text(json.dumps(layout),encoding="ascii")
        hclk.verify(json.loads(final.read_bytes())["modules"]["top"])
    else:
        # Trace each driver-to-pin path from the file the packer reads.
        run(["nextpnr-himbaechel","--device","GW2AR-LV18QN88C8/I7","--vopt","family=GW2A-18C",
             "--run","d16/audit.py"])
    run(["gowin_pack","-d","GW2A-18C","-o","build/d16/cart.fs","build/d16/routed.json"],"d16/pack.log")
    if any(sha(path)!=digest for path,digest in inputs.items()):
        raise RuntimeError("The hardware changed during the build. Rerun synthesis.")
    report=dict(seed=seed,shared_hclk=shared,inputs=inputs,bitstream=sha("build/d16/cart.fs"))
    (WORK/"board.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Built",WORK/"cart.fs",report["bitstream"][:8])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=2)
    parser.add_argument("--route-only",action="store_true")
    parser.add_argument("--shared", action="store_true",
                        help="Reproduce the experimental CA6D clock tree instead of the TV-tested one")
    args=parser.parse_args()
    if not args.route_only:
        synth()
    route(args.seed,args.shared)
