"""Synthesize the combined Tang image. No game data goes into the FPGA configuration."""
import argparse
from hashlib import sha256
import json

import os
import sys
from pathlib import Path
from tools.fpga import ROOT, BUILD, run, transmitter_reset, place_data_outputs, verify_clocks, environment
from d16.rtl import tables
from . import WORK
from .wiring import adapt, ADAPTERS

RTL = ["rtl/"+n+".v" for n in ("video","phy","serial","probe","cpu","av","memcheck","host","beacon_io")]
GAME = ["d16/"+n+".v" for n in ("pad",)]
DOCK = ["dock/"+n+".v" for n in ("limits","mixer","loader","cache","desk","scan","ports","bus","system","top")]
PORTS = ["build/dock/"+p.split("/")[1] for p in ADAPTERS]
INPUTS = RTL+GAME+DOCK+ADAPTERS+[
    "d16/timing.sdc","rtl/tang.cst","rtl/station.cst","scripts/beacon-clocks.py",
    "scripts/beacon_hdmi.py","tools/fpga.py","d16/rtl.py","d16/audit.py","dock/audit.py","dock/rtl.py",
    "dock/wiring.py","dock/link.py","dock/pack.py","dock/place.py","build/station-loader.hex","build/face.hex","build/raster.hex",
    "build/pens.hex","build/pointer.hex","build/pens-hd.hex","build/coast.hex"]
FLAGS = ["-DGENESIS_AUDIO","-DBEACON","-DSTATION"]
DEVICE = ["--device","GW2AR-LV18QN88C8/I7","--vopt","family=GW2A-18C"]


def digest(path):
    return sha256((ROOT/path).read_bytes()).hexdigest()


def prepare():
    adapt()
    tables()
    (WORK/"dock.cst").write_bytes((ROOT/"rtl/tang.cst").read_bytes()+b"\n"+(ROOT/"rtl/station.cst").read_bytes())


def place_memory(module):
    """Hold the memory banks at the sites of the TV-tested 1A9F layout.

    All nine geometry banks stay in the middle row. The frequently
    accessed painter tables stay at the other edge from the HDMI pairs.
    This changes placement only. No clock, delay or timing exception.
    """
    groups = {
        "bus.ram": [(28,45),(16,9),(28,9),(43,45)],
        "bus.rom": [(16,45),(19,45),(22,45),(7,45),(4,45),(25,45),(13,45),(4,9),
                    (31,45),(34,45),(10,45),(46,45),(19,27),(4,27),(49,45),(1,27)],
        "cartridge.gpu.layers": [(25,9),(19,9)],
        "cartridge.gpu.painter.colors": [(46,9),(49,9)],
        "cartridge.gpu.painter.horizon": [(7,9)],
        "cartridge.gpu.painter.pixels": [(13,9)],
        "cartridge.gpu.painter.reciprocal": [(10,9)],
        "cartridge.gpu.textures": [(43,9)],
        "desk.font": [(40,9)],
        "scan.colors": [(37,9)],
        "scan.pens": [(43,27)],
        "scan.strip": [(40,45),(37,45)],
        "vdp.commands": [(22,9)],
        "vdp.line": [(31,9)],
        "vdp.raster_pen": [(46,27)],
        "vdp.sprite_pen": [(34,9)],
    }
    for i,x in enumerate((37,34,40,31,10,7,22,13,16)):
        groups[f"cartridge.gpu.rays.cache.bank[{i}].store"] = [(x,27)]
    coords = {f"system_bus.{group}.0.{i}":f"X{x}Y{y}/BSRAM"
              for group,sites in groups.items() for i,(x,y) in enumerate(sites)}
    cells = module["cells"]
    memories = {key for key,c in cells.items() if c["type"] in ("SP","SPX9","SDPX9B","DPX9B")}
    if set(coords) != memories or len(set(coords.values())) != 46:
        raise RuntimeError("Expected the 46 resident block memories")
    for name,site in coords.items():
        cells[name]["attributes"]["BEL"] = site


def place_multipliers(module):
    """Keep the GPU multipliers in the same DSP tiles as the steady 1A9F."""
    wide = {
        "first_z":["28 18 10"], "gx":["28 18 01"],
        "gy":["10 18 11","1 36 10","1 36 11"], "ix":["10 18 01"],
        "painter.raw_t":["10 18 10"], "painter.wx":["19 18 01"], "painter.wy":["10 18 00"],
        "rays.a0":["19 36 01"], "rays.a1":["28 36 00"],
        "rays.b0":["19 36 11"], "rays.b1":["19 36 10"],
        "rays.f0":["28 36 01"], "rays.f1":["19 36 00"],
        "rays.g0":["10 36 01"], "rays.g1":["10 36 10"],
        "rays.t0":["1 36 01"], "rays.t1":["10 36 00"],
        "scaled":["19 18 00"], "step_product":["28 18 00"], "cartridge.product":["1 36 00"],
    }
    small = {"first_z":["19 18 12"], "desk.icon_addr":["28 36 10"],
             "scan.colors.0.0":["19 18 10","37 18 01","37 18 00"]}
    for name,cell in sorted(module["cells"].items()):
        kind=cell["type"]
        if kind not in ("MULT18X18","MULT9X9"):
            continue
        key=name.removeprefix("system_bus.").removeprefix("cartridge.gpu.")
        coords=wide if kind=="MULT18X18" else small
        match,=(k for k in coords if key.startswith(k+"_"))
        x,y,unit=coords[match].pop(0).split()
        cell["attributes"]["BEL"]=f"X{x}Y{y}/{kind}{unit}"
    if any(wide.values()) or any(small.values()):
        raise RuntimeError("Expected 22 wide multipliers and 5 small ones")


def synth():
    prepare()
    inputs = {path:digest(path) for path in INPUTS}
    run(["yosys","-p","read_verilog -sv "+" ".join(FLAGS+RTL+GAME+PORTS+DOCK)+
         "; synth_gowin -top top -json build/dock/design.json"],"dock/synth.log")
    circuit=json.loads((WORK/"design.json").read_bytes())
    module=circuit["modules"]["top"]
    module["cells"]["clocks.divider"]["attributes"]["BEL"]="X28Y54/CLKDIV_HCLK1_SECT0"
    transmitter_reset(module)["attributes"]["BEL"]="X33Y37/DFF0"
    place_data_outputs(module)
    place_memory(module)
    place_multipliers(module)
    (WORK/"design.json").write_text(json.dumps(circuit),encoding="ascii")
    (WORK/"inputs.json").write_text(json.dumps(inputs))


def route(seed=2):
    from scripts.beacon_hdmi import direct_clock
    inputs=json.loads((WORK/"inputs.json").read_bytes())
    run(["nextpnr-himbaechel","--json","build/dock/design.json","--write","build/dock/layout.json",
         *DEVICE,"--vopt","cst=build/dock/dock.cst","--freq","74.25","--seed",str(seed),
         "--placer-heap-cell-placement-timeout","16384",
         "--sdc","d16/timing.sdc","--pre-place","dock/place.py","--pre-route","dock/link.py",
         "--log","build/dock/next.log","--report","build/dock/timing.json"],"dock/route.log")
    layout=json.loads((WORK/"layout.json").read_bytes())
    direct_clock(layout["modules"]["top"])
    ref=WORK/"routed.json"
    ref.write_text(json.dumps(layout),encoding="ascii")
    verify_clocks(ref)
    run(["nextpnr-himbaechel",*DEVICE,"--run","dock/audit.py"])
    package(inputs,seed)


def package(inputs,seed):
    suite=environment().get("YOSYSHQ_ROOT")
    python=sys.executable
    if suite:
        path=Path(suite)/("lib/python3.exe" if os.name=="nt" else "bin/tabbypy3")
        if path.exists():
            python=str(path)
    run([python,"dock/pack.py"],"dock/pack.log")
    if any(digest(path)!=value for path,value in inputs.items()):
        raise RuntimeError("The hardware changed during the build. Rerun synthesis.")
    report=dict(seed=seed,inputs=inputs,bitstream=digest("build/dock/dock.fs"))
    (WORK/"board.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Built",WORK/"dock.fs",report["bitstream"][:8])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=2)
    parser.add_argument("--route-only",action="store_true")
    parser.add_argument("--synth-only",action="store_true")
    args=parser.parse_args()
    if not args.route_only:
        synth()
    if not args.synth_only:
        route(args.seed)
