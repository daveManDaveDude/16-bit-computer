"""Bundle the offline simulator and the two volatile bitstreams in a portable zip."""
import argparse
import hashlib
import json
import posixpath
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from .fpga import ROOT, BUILD
from .tang import read_fs
from .web import bundle, flight
from genesis.art import assets
from genesis.glimmer import compile_file


# Only explicitly listed source files enter the release. A checkout can
# contain personal experiments in the same directories.
SOURCES = {
    "compiler": """
        blocks.gl code.gl disk.gl forge.gl runtime.gl scan.gl symbols.gl tree.gl""",
    "docs": """
        architecture.md audio.md forge.md glimmer.md journal.md lab.md orbit.md play.md
        testing.md""",
    "docs/images": """
        beacon.png carrier.png game.png guide.png memory.png nova.png orbit.png
        title.png""",
    "examples": """
        drift.gl flight.keys hello.gl sum.asm""",
    "genesis": """
        __init__.py __main__.py art.py cells.py font.py gatevideo.py glimmer.py isa.py
        machine.py nand.py parts.py scenery.py sound.py video.py""",
    "rtl": """
        av.v bars.v cpu.v display.v effects.v phy.v probe.v serial.v system.v tang.cst
        timing.sdc top.v video.v workshop.v""",
    "scripts": """
        setup-cad.ps1""",
    "software": """
        beacon.gl bios.gl boot.gl fleet.gl flight.gl orbit.gl sundiver.gl""",
    "tests": """
        __init__.py av_tb.v blank_tb.v columns.js controller_check.py core_tb.v desktop.js
        effects.js effects_tb.v endurance.js endurance_tb.v forge.js forge_tb.v
        gameplay.js hdmi_receiver.hpp link_tb.v phase_check.vh rewind.js scanout.cpp scanout.js scanout.v switch_tb.v
        simulator.js test_audio.py test_cells.py test_cli.py test_core.py test_forge.py
        test_glimmer.py test_hdmi.py test_links.py test_pad.py test_video.py test_workshop.py
        uart_tb.v video_tb.v workshop_tb.vh""",
    "tools": """
        __init__.py board.py bootstrap.py build.py device_test.py disk.py endurance.py
        forge_rtl.py fpga.py gallery.py hdmi.py native.js pack.py pad.py pad_audio.py prove.py
        replay.py scanout.py serve.py tang.py verify.py web.py workshop.py""",
    "web": """
        app.js drive.js effects.js index.html logic.js machine.js panels.css probes.js
        raster.js rewind.js studio.css studio.js style.css timing.js""",
}
FILES = [
    ".gitattributes", ".gitignore", "README.md", "Play Sundiver.cmd", "Load FPGA.cmd",
    "Load HDMI Sound.cmd", "build/genesis-audio.fs", "build/board-audio.json",
    "Load Cartridge.cmd", "FPGA Controller.cmd", "build/Genesis.html", "build/genesis.fs",
    "build/forge.hex", "build/board.json", "build/config.vh", "build/program.hex",
    "build/tiles.hex", "build/pens.hex", "build/raster.hex", "build/sky.hex",
]
FILES += [f"{root}/{name}" for root, names in SOURCES.items() for name in names.split()]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_links(data):
    """Check the included docs against the archive, even with a larger checkout."""
    for name,body in data.items():
        if not name.endswith(".md"):
            continue
        for url in re.findall(r"\]\(([^)]+)\)",body.decode("utf-8")):
            if url.startswith(("https://","http://","#")):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name),url.split("#")[0]))
            if target not in data and not any(p.startswith(target+"/") for p in data):
                raise ValueError(f"Missing local link in {name}: {url}")


def check_board(variant):
    image=BUILD/("genesis"+variant+".fs")
    manifest=json.loads((BUILD/("board"+variant+".json")).read_text(encoding="ascii"))
    for path,sha in manifest["inputs"].items():
        if digest((ROOT/path).read_bytes())!=sha:
            raise ValueError(f"Rebuild the bitstream after changing {path}")
    if digest(image.read_bytes())!=manifest["bitstream"]:
        raise ValueError(f"{image.name} does not match build manifest")
    return read_fs(image)[1]


def package(output):
    output.parent.mkdir(exist_ok=True)
    program=(BUILD/"program.hex").read_text().splitlines()
    sim=json.loads((BUILD/"game.json").read_text(encoding="utf-8"))
    if [int(w,16) for w in program] != sim["rom"]+[1]*(len(program)-len(sim["rom"])):
        raise ValueError("Simulator ROM differs from the hardware program")
    source = compile_file(ROOT / "software/boot.gl")
    if source.image.words != sim["rom"] or assets() != sim["art"]:
        raise ValueError("Rebuild the cartridge after changing the program or artwork.")
    for name in SOURCES["software"].split():
        if (ROOT/"software"/name).read_text(encoding="utf-8").splitlines()!=sim["sources"].get(name):
            raise ValueError(f"Rebuild the workbench after editing {name}")
    if not flight():
        raise ValueError("The demo belongs to a different cartridge. See docs/testing.md.")
    code=check_board("")
    tv=check_board("-audio")
    bundle(release_files=set(FILES))
    data = {}
    for path in FILES:
        b = (ROOT/path).read_bytes()
        if path.endswith(".cmd"):
            b = b.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n")
        data[path]=b
    data["START HERE.txt"]=(
        "PROJECT GENESIS  /  SUNDIVER\r\n\r\n"
        "Extract the entire archive. Open build/Genesis.html in a desktop browser.\r\n"
        "Hold Space to launch and shoot. Arrows move. X activates Nova. Esc opens Beacon.\r\n"
        "Or choose Watch flight on the fresh title screen and take over with a game key.\r\n"
        "Press M for browser effects.\r\n\r\n"
        "TANG NANO 20K\r\n"
        "Run Load HDMI Sound.cmd to play Sundiver with 720p60 video and TV sound.\r\n"
        "Tap either button to launch. Shots fire automatically. Tap both for Nova.\r\n"
        "The title screen is silent. Sound starts when you launch.\r\n"
        "For video only and replaceable cartridges, run Load FPGA.cmd instead.\r\n"
        "Both loaders use volatile SRAM. Reload after power loss. They require\r\n"
        "Windows, Python 3.11+ and the stock D2XX driver. Close FPGA Controller\r\n"
        "before loading. With either build, FPGA Controller.cmd adds PC keys.\r\n"
        "Leave PC sound off when using the TV speakers to avoid duplicate effects.\r\n\r\n"
        "Read docs/play.md and docs/orbit.md for controls and BASIC.\r\n"
        "Follow docs/lab.md to trace a pixel back to its Glimmer code.\r\n"
        "Open Studio to edit Glimmer and rebuild a cartridge. See docs/forge.md.\r\n"
        "After Load FPGA.cmd, use Load Cartridge.cmd to run a .hex file or compile\r\n"
        "a .gl program on the Tang. Load HDMI Sound.cmd restores the game with audio.\r\n"
        "The archive includes the full source, artwork generators and tests.\r\n"
        "See README.md to build it and docs/testing.md to run verification.\r\n"
        "https://github.com/daveManDaveDude/16-bit-computer\r\n"
        f"TV {tv:04X}   Workshop {code:04X}   {len(sim['rom'])} ROM words\r\n").encode("ascii")
    check_links(data)
    data["SHA256SUMS.txt"]="".join(digest(b)+"  "+p+"\n" for p,b in data.items()).encode("ascii")
    with ZipFile(output,"w") as z:
        for path,b in data.items():
            z.writestr(ZipInfo("Genesis16/"+path,(2026,12,27,0,0,0)),b,compress_type=ZIP_DEFLATED,
                       compresslevel=9)
    with ZipFile(output) as z:
        for path,b in data.items():
            if z.read("Genesis16/"+path)!=b:
                raise OSError(f"Archive failed readback for {path}")
    print(f"Verified {output.name} ({output.stat().st_size:,} bytes), TV {tv:04X}, Workshop {code:04X}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish",action="store_true",help="write into release/ for the source repository")
    args = ap.parse_args()
    package((ROOT/"release" if args.publish else BUILD)/"Genesis16.zip")
