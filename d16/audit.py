"""Trace D16's HDMI paths through nextpnr's device database.

Capture only the routes to the transmitter. Other branches of the same
nets, such as the video test port or the renderer, differ between systems.
The reference is the TV-tested 55D9 layout of the Beacon desktop.
"""
from hashlib import sha256
import json
from pathlib import Path

PLL = "X55Y45/PLL"
DIVIDER = "X28Y54/CLKDIV_HCLK1_SECT0"
LOCK_ROOT = "X53Y45/F2"
# Normalized, sorted outputs from capture() on Beacon 55D9. The path
# from PLL LOCK to CLKDIV RESETN is checked independently. On E863
# that one route is different and only releases the divider at startup.
BEACON = "d207417b4c7bf2026f4d14897a10430a2588d0e4f5b42f96cdd194109891a939"
RESET_PATH = """
X53Y45/F2 X53Y45/W810/F2 X45Y45/W820/W818 X37Y45/W830/W828
X29Y45/S830/W838 X29Y53/W250/S838 X27Y53/S250/W252 X27Y54/B5/S251
""".split()


def path_to(device, routing, wire):
    """Follow a sink to its unique driver. Reject holes, loops and wrong switches."""
    route = []
    seen = set()
    while True:
        if wire not in routing or wire in seen:
            raise RuntimeError("Broken path at " + wire)
        seen.add(wire)
        pip = routing[wire]
        if not pip:
            return [wire,*reversed(route)]
        if device.getPipDstWire(pip) != wire:
            raise RuntimeError("Incorrect destination for " + pip)
        route.append(pip)
        wire = device.getPipSrcWire(pip)


def capture(device, module):
    from scripts.beacon_hdmi import connections, routes
    cells = {c["attributes"]["NEXTPNR_BEL"]:c for c in module["cells"].values()
             if "NEXTPNR_BEL" in c["attributes"]}
    bits = {n["bits"][0]:n["attributes"]["ROUTING"] for n in module["netnames"].values()
            if len(n["bits"]) == 1 and "ROUTING" in n["attributes"]}
    record = {}
    def trace(site, pin):
        wire = device.getBelPinWire(site,pin)
        net = cells[site]["connections"][pin][0]
        record[site+"."+pin] = path_to(device,routes(bits[net]),wire)
    def settings(site):
        cell = cells[site]
        attributes = {k:v for k,v in cell["attributes"].items() if k not in ("src","hdlname")}
        record[site+".settings"] = [cell["type"],attributes,cell["parameters"]]

    settings(PLL)
    settings(DIVIDER)
    trace(PLL, "CLKIN")
    trace(DIVIDER, "RESETN")
    trace(DIVIDER, "HCLKIN")
    # The PLL lock signal also drives reset logic in two other domains.
    lock = routes(module["netnames"]["locked"]["attributes"]["ROUTING"])
    for wire in lock:
        if path_to(device, lock, wire)[0] != LOCK_ROOT:
            raise RuntimeError("PLL lock net has more than one source")
    lanes = [f"X{x}Y54" for x in (29,33,39,23)]
    for site in lanes:
        for suffix in ("/IOLOGICAO","/IOBA","/IOBB"):
            settings(site+suffix)
        for pin in ("PCLK","FCLK","RESET"):
            trace(site+"/IOLOGICAO",pin)
    for lane, bit, origin, _ in connections():
        trace(lanes[lane]+"/IOLOGICAO",f"D{bit}")
        trace(origin,"CLK")
    trace("X33Y37/DFF0","CLK")
    return record


def fingerprint(record):
    return sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()


def verify(record):
    control = DIVIDER + ".RESETN"
    if record.get(control) != RESET_PATH:
        raise RuntimeError("Divider startup route differs from D16 E863")
    paths = {k:v for k,v in record.items() if k != control}
    if len(paths) != 89 or fingerprint(paths) != BEACON:
        raise RuntimeError("HDMI routing or pin settings differ from Beacon 55D9")
    print("Verified 89 Beacon HDMI paths and settings plus D16's divider startup path.")


if "ctx" in globals():
    import sys
    sys.path.insert(0,str(Path.cwd()))
    path = Path("build/d16/routed.json")
    verify(capture(ctx,json.loads(path.read_bytes())["modules"]["top"]))
