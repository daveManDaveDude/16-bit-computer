"""Build Genesis with OSS CAD Suite. Run from the checkout or any other path."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"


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
    result = subprocess.run(args, cwd=ROOT, env=environment(), input="", stdout=subprocess.PIPE,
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


def verify_clocks(path):
    """A timing pass alone did not ensure a picture on HDMI 2."""
    m=next(iter(json.loads(path.read_bytes())["modules"].values()))
    sites={v["type"]:v["attributes"]["NEXTPNR_BEL"] for v in m["cells"].values()
           if v["type"] in ("rPLL","BUFG","CLKDIV")}
    if (sites.get("rPLL") not in ("X0Y45/PLL","X55Y45/PLL") or
            sites.get("BUFG")!="X0Y27/BUFG0" or sites.get("CLKDIV")!="X28Y54/CLKDIV_HCLK1_SECT0"):
        raise RuntimeError(f"Unexpected Beacon clock sites {sites}")
    lanes={23:"GB20",29:"GB00",33:"GB00",39:"GB00"}
    pixel=set(m["netnames"]["clk"]["attributes"]["ROUTING"].split(";"))
    fast=set(m["netnames"]["fast"]["attributes"]["ROUTING"].split(";"))
    pll="BRPLL0CLK0" if sites["rPLL"].startswith("X55") else "BLPLL0CLK0"
    if (f"X27Y27/SPINE16/{pll}" not in fast or "X27Y27/SPINE18/BHCLK1CLKDIV" not in pixel):
        raise RuntimeError("Unexpected HDMI clock spine")
    for x,branch in lanes.items():
        if (any(f"X{x}Y54/CLK{p}/{branch}" not in pixel for p in (0,1)) or
                f"X{x}Y54/FCLKA/HCLK_OUT{int(x!=23)}" not in fast):
            raise RuntimeError(f"HDMI lane X{x} differs from the TV-tested clock tree")
    print(f"Beacon {pll} and all four HDMI clock routes match a TV-tested layout.")


def build(name, seed=2):
    BUILD.mkdir(exist_ok=True)
    out = "build/" + name
    files = ["video", "phy", "serial", "probe"]
    desktop = name == "beacon"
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
    sources = " ".join("rtl/" + f + ".v" for f in files)
    inputs = sources.split()+["rtl/timing.sdc","rtl/tang.cst"]
    if desktop:
        inputs += ["build/"+f+".hex" for f in ("loader","tiles","raster","pens","face","icons",
                                             "pointer","pens-hd","coast")]
        inputs.append("scripts/beacon-clocks.py")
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
        (ROOT/(out+".json")).write_text(json.dumps(circuit),encoding='ascii')
    run(["nextpnr-himbaechel", "--json", out + ".json", "--write", out + "-routed.json",
         "--device", "GW2AR-LV18QN88C8/I7", "--vopt", "family=GW2A-18C",
         "--vopt", "cst=rtl/tang.cst", "--freq", "74.25", "--seed", str(seed),
         "--sdc", "rtl/timing.sdc",
         *(["--pre-place","scripts/beacon-clocks.py"] if desktop else []),
         "--report", out + "-timing.json"], name + "-route.log")
    if desktop:
        verify_clocks(ROOT/(out+"-routed.json"))
    run(["gowin_pack", "-d", "GW2A-18C", "-o", out + ".fs", out + "-routed.json"],
        name + "-pack.log")
    if name!="bars":
        if any(sha(path)!=before for path,before in hashes.items()):
            raise RuntimeError("Inputs changed during the build. Rebuild before programming.")
        report = dict(seed=seed, inputs=hashes, bitstream=sha(out+".fs"))
        manifest = "board-beacon.json" if desktop else "board-audio.json" if audio else "board.json"
        (BUILD/manifest).write_text(json.dumps(report,indent=2)+"\n",encoding="ascii")
    print(ROOT / (out + ".fs"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["bars", "genesis", "genesis-audio", "beacon"], default="genesis", nargs="?")
    parser.add_argument("--seed", type=int, default=2)
    options = parser.parse_args()
    build(options.target, options.seed)
