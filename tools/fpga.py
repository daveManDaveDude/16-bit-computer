"""Build Genesis with OSS CAD Suite. Run from the checkout or any other path."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"


def synthesis_directory(folder):
    """ABC9 splits unquoted scratch paths and treats # as a comment."""
    def usable(path):
        return "#" not in path and not any(ch.isspace() for ch in path)

    for candidate in (folder, Path(tempfile.gettempdir())):
        path = str(candidate)
        if usable(path):
            return path
        if os.name == "nt":
            import ctypes
            short = ctypes.create_unicode_buffer(32768)
            size = ctypes.windll.kernel32.GetShortPathNameW(path,short,len(short))
            if 0 < size < len(short) and usable(short.value) and candidate.samefile(short.value):
                return short.value
    raise OSError("Set TEMP to a writable directory without spaces or # for FPGA synthesis.")


def environment():
    suite = Path(os.getenv("YOSYSHQ_ROOT", ROOT / ".tools" / "oss-cad-suite"))
    env = os.environ.copy()
    # ABC treats a '#' in some Windows sandbox temp paths as a comment.
    BUILD.mkdir(exist_ok=True)
    env.update(TMP=str(BUILD), TEMP=str(BUILD), TMPDIR=str(BUILD))
    if suite.is_dir():
        env["YOSYSHQ_ROOT"] = str(suite)
        paths = [str(suite / "bin"), str(suite / "lib")]
        env["PATH"] = os.pathsep.join(paths+[p for p in env["PATH"].split(os.pathsep) if p not in paths])
        if os.name == "nt":
            env["PYTHON_EXECUTABLE"] = str(suite / "lib" / "python3.exe")
            # On Windows CreateProcess searches the *parent* PATH.
            os.environ["PATH"] = env["PATH"]
    return env


def run(args, logfile=None):
    print("+", " ".join(map(str, args)), flush=True)
    start = time.monotonic()
    # On Windows the bundled Icarus driver can crash before parsing when it
    # inherits a closed stdin handle. All CAD steps here are non-interactive.
    env = environment()
    if args[0] == "yosys":
        scratch = synthesis_directory(BUILD)
        env.update(TMP=scratch, TEMP=scratch, TMPDIR=scratch)
    result = subprocess.run(args, cwd=ROOT, env=env, input="", stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if logfile:
        (BUILD / logfile).write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        print(result.stdout[-3600:])
        raise SystemExit(f"{args[0]} failed ({result.returncode}): see {logfile}")
    for line in result.stdout.splitlines():
        if not logfile or "Max frequency" in line or "ERROR:" in line or "Device utilisation" in line:
            print(line)
    print(f"{time.monotonic() - start:.1f} s", flush=True)
    return result.stdout


def transmitter_reset(module):
    """Identify the serializer reset register by connectivity, independent of Yosys names."""
    cells = module["cells"].values()
    lanes = [c["connections"] for c in cells if c["type"] == "OSER10"]
    nets = module["netnames"]
    if len(lanes) != 4 or any(l["RESET"] != lanes[0]["RESET"] or
                              l["PCLK"] != nets["clk"]["bits"] or
                              l["FCLK"] != nets["fast"]["bits"] for l in lanes):
        raise RuntimeError("Expected four HDMI serializers with shared clocks and reset")
    drivers = [c for c in cells if c["type"] == "DFFNS" and c["connections"]["Q"] == lanes[0]["RESET"]]
    if len(drivers) != 1:
        raise RuntimeError("Expected one falling-edge register for HDMI reset")
    return drivers[0]


def place_data_outputs(module):
    """Pin each LUT and its register together. nextpnr packs them as a pair."""
    from scripts.beacon_hdmi import connections
    cells = module["cells"]
    registers = {c["connections"]["Q"][0]: c for c in cells.values()
                 if c["type"] == "DFF" and c["connections"].get("Q")}
    luts = {c["connections"]["F"][0]: c for c in cells.values()
            if c["type"].startswith("LUT") and c["connections"].get("F")}
    for lane, bit, site, _ in connections():
        pin = cells[f"hdmi.lane[{lane}].ser"]["connections"][f"D{bit}"][0]
        reg = registers[pin]
        source = luts[reg["connections"]["D"][0]]
        reg["attributes"]["BEL"] = site
        source["attributes"]["BEL"] = site.replace("DFF", "LUT")


def verify_data_outputs(module):
    from scripts.beacon_hdmi import connections
    seen = set()
    for lane, bit, site, path in connections():
        name = f"hdmi.lane[{lane}].bits[{bit}]"
        net = module["netnames"][name]
        pins = module["cells"][f"hdmi.lane[{lane}].ser"]["connections"]
        wires = net["attributes"]["ROUTING"].split(";")
        if (pins[f"D{bit}"] != net["bits"] or site.replace("/DFF", "/Q") not in wires[::3]
                or not set(path).issubset(wires[1::3])):
            raise RuntimeError(f"Unexpected HDMI route on lane {lane} data bit {bit}")
        seen.add((lane,bit))
    if len(seen) != 30:
        raise RuntimeError("Incomplete HDMI data routing table")


def verify_clocks(path):
    """A timing pass alone did not ensure a picture on HDMI 2."""
    from scripts.beacon_hdmi import RESET_PATHS, verify_fast
    m=next(iter(json.loads(path.read_bytes())["modules"].values()))
    sites={v["type"]:v["attributes"]["NEXTPNR_BEL"] for v in m["cells"].values()
           if v["type"] in ("rPLL","BUFG","CLKDIV")}
    if (sites.get("rPLL")!="X55Y45/PLL" or
            sites.get("BUFG")!="X0Y27/BUFG0" or sites.get("CLKDIV")!="X28Y54/CLKDIV_HCLK1_SECT0"):
        raise RuntimeError(f"Unexpected Beacon clock sites {sites}")
    if transmitter_reset(m)["attributes"].get("NEXTPNR_BEL")!="X33Y37/DFF0":
        raise RuntimeError("Unexpected HDMI serializer reset site")
    reset=m["netnames"]["hdmi.hold_tx[3]"]["attributes"]["ROUTING"].split(";")
    if set(reset[1::3]) - {""} != set(RESET_PATHS):
        raise RuntimeError("HDMI serializer reset routing differs from B550")
    lanes={23:"GB20",29:"GB00",33:"GB00",39:"GB00"}
    pixel=set(m["netnames"]["clk"]["attributes"]["ROUTING"].split(";"))
    verify_fast(m)
    if ("X27Y27/SPINE18/BHCLK1CLKDIV" not in pixel or
            m["cells"]["clocks.pll"]["connections"]["CLKOUT"]!=m["netnames"]["fast"]["bits"] or
            m["cells"]["clocks.divider"]["connections"]["HCLKIN"]!=m["netnames"]["fast"]["bits"] or
            m["cells"]["clocks.divider"]["connections"]["CLKOUT"]!=m["netnames"]["clk"]["bits"]):
        raise RuntimeError("Unexpected HDMI clock spine")
    for x,branch in lanes.items():
        if any(f"X{x}Y54/CLK{p}/{branch}" not in pixel for p in (0,1)):
            raise RuntimeError(f"HDMI lane X{x} differs from the TV-tested clock tree")
    verify_data_outputs(m)
    print("Verified the direct HDMI clock, pixel clock, shared reset and all 30 data inputs.")


def build(name, seed=2):
    BUILD.mkdir(exist_ok=True)
    out = "build/" + name
    files = ["video", "phy", "serial", "probe"]
    station = name == "station"
    desktop = name == "beacon" or station
    if name == "bars":
        files.append("bars")
    elif desktop:
        files += ["cpu", "display", "sdram", "memcheck", "host", "beacon_io",
                  "underlay", "desktop", "beacon_system", "beacon"]
    else:
        files += ["cpu", "display", "system", "workshop", "top"]
    audio = name == "genesis-audio" or desktop
    if audio:
        files += ["effects", "av"]
    options = "-DGENESIS_AUDIO " if audio else ""
    if desktop:
        options += "-DBEACON "
    if station:
        files += ["station"]
        options += "-DSTATION "
    sources = " ".join("rtl/" + f + ".v" for f in files)
    inputs = sources.split()+["rtl/timing.sdc","rtl/tang.cst"]
    cst = "rtl/tang.cst"
    if station:
        inputs.append("rtl/station.cst")
        cst = "build/station.cst"
        (ROOT/cst).write_bytes((ROOT/"rtl/tang.cst").read_bytes()+b"\n"+(ROOT/"rtl/station.cst").read_bytes())
    if desktop:
        inputs += ["build/"+f+".hex" for f in ("loader","tiles","raster","pens","face","icons",
                                             "pointer","pens-hd","coast")]
        inputs += ["scripts/beacon-clocks.py","scripts/beacon_hdmi.py","tools/fpga.py"]
        if station:
            inputs.remove("build/loader.hex")
            inputs.append("build/station-loader.hex")
    elif name!="bars":
        inputs += ["build/"+f+".hex" for f in ("program","tiles","raster","sky","pens")]
        inputs.append("build/config.vh")
    def sha(path):
        return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
    hashes = {path:sha(path) for path in inputs}
    run(["yosys", "-p", f"read_verilog -sv {options}{sources}; synth_gowin -top top -json {out}.json"],
        name + "-synth.log")
    if audio:
        # Keep the HDMI divider at the site used by both TV-tested
        # routes. Only constrain the extra audio build. The existing
        # video-only layout already uses this site with its default seed.
        circuit=json.loads((ROOT/(out+".json")).read_bytes())
        circuit['modules']['top']['cells']['clocks.divider']['attributes']['BEL']='X28Y54/CLKDIV_HCLK1_SECT0'
        if desktop:
            transmitter_reset(circuit["modules"]["top"])["attributes"]["BEL"]="X33Y37/DFF0"
            place_data_outputs(circuit["modules"]["top"])
        (ROOT/(out+".json")).write_text(json.dumps(circuit),encoding='ascii')
    routed = out + "-routed.json"
    layout = out + "-layout.json" if desktop else routed
    run(["nextpnr-himbaechel", "--json", out + ".json", "--write", layout,
         "--device", "GW2AR-LV18QN88C8/I7", "--vopt", "family=GW2A-18C",
         "--vopt", "cst="+cst, "--freq", "74.25", "--seed", str(seed),
         "--sdc", "rtl/timing.sdc",
         *(["--pre-place","scripts/beacon-clocks.py","--pre-route","scripts/beacon_hdmi.py"] if desktop else []),
         "--report", out + "-timing.json"], name + "-route.log")
    if desktop:
        from scripts.beacon_hdmi import direct_clock
        circuit = json.loads((ROOT/layout).read_bytes())
        direct_clock(circuit["modules"]["top"])
        (ROOT/routed).write_text(json.dumps(circuit),encoding='ascii')
        verify_clocks(ROOT/routed)
    run(["gowin_pack", "-d", "GW2A-18C", *(["--mspi_as_gpio"] if station else []), "-o", out + ".fs", routed],
        name + "-pack.log")
    if name!="bars":
        if any(sha(path)!=before for path,before in hashes.items()):
            raise RuntimeError("Inputs changed during the build. Rebuild before programming.")
        report = dict(seed=seed, inputs=hashes, bitstream=sha(out+".fs"))
        manifest = "board-beacon.json" if desktop else "board-audio.json" if audio else "board.json"
        if station:
            manifest = "board-station.json"
        (BUILD/manifest).write_text(json.dumps(report,indent=2)+"\n",encoding="ascii")
    print(ROOT / (out + ".fs"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["bars", "genesis", "genesis-audio", "beacon", "station"], default="genesis", nargs="?")
    parser.add_argument("--seed", type=int, default=2)
    options = parser.parse_args()
    build(options.target, options.seed)
