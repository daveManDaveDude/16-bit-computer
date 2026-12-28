# nextpnr creates the component 9-bit multiplier and pre-adder sites
# after reading the synthesized JSON. Set BELs for the whole block.
from pathlib import Path
import json
import runpy

runpy.run_path("scripts/beacon-clocks.py",init_globals=globals())
sites={}
cells=json.loads(Path("build/dock/design.json").read_bytes())["modules"]["top"]["cells"]
for name,cell in cells.items():
    kind=cell["type"]
    if kind not in ("MULT9X9","MULT18X18"):
        continue
    tile,unit=cell["attributes"]["BEL"].split("/"+kind)
    member=name+"_aux$"
    if kind=="MULT9X9":
        sites[member]=tile+"/PADD9"+unit
    else:
        for i in range(4):
            part="MULT9X9" if i&1 else "PADD9"
            index=2*int(unit[1])+i//2
            sites[member+(str(i) if i else "")]=f"{tile}/{part}{unit[0]}{index}"
dummy={name:cell for name,cell in ctx.cells if cell.type=="DUMMY_CELL"}
if set(sites)!=set(dummy) or len(set(sites.values()))!=93:
    raise RuntimeError("Expected 93 multiplier component sites")
for name,site in sites.items():
    dummy[name].setAttr("BEL",site)
print("Placed 93 DSP component sites alongside their parent multipliers.")
