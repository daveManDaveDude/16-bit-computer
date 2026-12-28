"""Bundle the offline simulators, six Tang images and source in a portable zip."""
import argparse
import hashlib
import json
import posixpath
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from .fpga import ROOT, BUILD
from .tang import parse_fs
from .web import bundle, flight
from .desktop import bundle as desktop_bundle, check_media
from genesis.art import assets
from genesis.glimmer import compile_file


# Only explicitly listed source files enter the release. A checkout can
# contain personal experiments in the same directories.
SOURCES = {
    "compiler": """
        blocks.gl code.gl disk.gl forge.gl runtime.gl scan.gl symbols.gl tree.gl""",
    "d16": """
        __init__.py app.js app_test.js assets.py audit.py beam.v board.py build.py cases.js check.py
        combat.gl controls.py core.v cpu_trace.js draw.v episode.keys fixtures.js game.gl gates.js gpu.v hangar.keys hclk.py
        index.html interface.gl loader.v lockstep.py machine.js memory.v monitor.py pad.v pcm.v play.py player.gl
        playtest.js raster.js rays.v raytest.js replay.py rtl.py scope.js skills.js system.v tb_pad.v tb_rays.v
        tb_system.v test_cpu.cpp test_gpu.cpp test_system.cpp timing.sdc top.v vectors.js verify.py video.gl web.py world.gl""",
    "dock": """
        __init__.py audit.py board.py bus.v cache.v check.py controls.py desk.v document.hpp exercise.py gates.js graphics.py install.py
        limits.v loader.v media.py mixer.v pack.py place.py ports.v rtl.py scan.v software.py system.v tb.v test.cpp top.v
        episode.js frame.js input.js link.py machine.js replay.py signal.py vectors.js web.py web_test.js wiring.py""",
    "desktop": """
        apps.gl compiler.gl editing.gl editor.gl main.gl shell.gl system.gl volume.gl""",
    "firmware": """
        loader.gl station.gl""",
    "docs": """
        architecture.md audio.md d16.md dock.md desktop.md forge.md glimmer.md journal.md lab.md orbit.md play.md
        input.md startup.md flash-disc.md testing.md""",
    "docs/images": """
        desktop.png resident.png desk-large.png desk-control.png desk-memory.png desk-forge.png
        beacon.png carrier.png game.png guide.png memory.png nova.png orbit.png
        title.png pointer.png calculation.png""",
    "examples": """
        Flight.gl Sum.gl Notes.txt drift.gl flight.keys hello.gl sum.asm""",
    "genesis": """
        __init__.py __main__.py art.py beacon_art.py cells.py font.py gatevideo.py glimmer.py isa.py
        machine.py nand.py parts.py scenery.py sound.py video.py""",
    "rtl": """
        beacon.v beacon_io.v beacon_system.v desktop.v host.v memcheck.v sdram.v underlay.v
        av.v bars.v cpu.v display.v effects.v phy.v probe.v serial.v system.v tang.cst
        timing.sdc top.v video.v workshop.v station.cst station.v""",
    "scripts": """
        beacon-clocks.py beacon_hdmi.py setup-cad.ps1""",
    "software": """
        beacon.gl bios.gl boot.gl fleet.gl flight.gl orbit.gl sundiver.gl""",
    "tests": """
        depth.js beacon.js beacon_cpu.js beacon_io_tb.v beacon_system_tb.v desktop_tb.v host_tb.v
        beacon_link.cpp beacon_link.js beacon_scanout.v serializer.vh tmds_receiver.hpp
        sdr_chip.v sdram_tb.v test_beacon.py nor.v station_tb.v test_station.py test_d16.py test_dock.py dock_check.py
        __init__.py av_tb.v blank_tb.v columns.js controller_check.py core_tb.v desktop.js
        desk_check.py desk_tb.v desk_system_tb.v effects.js effects_tb.v endurance.js endurance_tb.v forge.js forge_tb.v
        gameplay.js hdmi_receiver.hpp link_tb.v phase_check.vh rewind.js scanout.cpp scanout.js scanout.v switch_tb.v
        pointer.js simulator.js test_audio.py test_cells.py test_cli.py test_core.py test_desk.py test_flash.py test_forge.py
        test_glimmer.py test_hdmi.py test_links.py test_pad.py test_video.py test_workshop.py station_check.vh
        uart_tb.v video_tb.v workshop_tb.vh""",
    "tools": """
        beacon.py beacon_link.py beacon_rtl.py beacon_test.py desktop.py volume.py station.py
        __init__.py board.py bootstrap.py build.py desk.py device_test.py disk.py endurance.py flash.py
        forge_rtl.py fpga.py gallery.py hdmi.py native.js pack.py pad.py pad_audio.py prove.py
        replay.py scanout.py serve.py tang.py verify.py web.py workshop.py""",
    "web": """
        beacon.html beacon.js desktop.js screen.js volume.js
        app.js drive.js effects.js index.html logic.js machine.js panels.css pointer.js probes.js
        raster.js rewind.js studio.css studio.js style.css timing.js""",
}
FILES = [
    ".gitattributes", ".gitignore", "README.md", "Play Sundiver.cmd", "Load FPGA.cmd",
    "Back Up Flash.cmd", "Flash Startup.cmd", "Flash Beacon.cmd", "Keyboard and Mouse.cmd", "Restore Startup.cmd",
    "Beacon Desktop.cmd", "Check Tang USB.cmd", "Try Beacon.cmd", "Save Editor Copy.cmd",
    "Flash Standalone Beacon.cmd", "Copy Tang Files.cmd",
    "Resident D16.cmd", "build/dock/board.json", "build/dock/dock.fs",
    "D16 on Tang.cmd", "D16 Simulator.cmd", "build/d16/board.json", "build/d16/cart.fs",
    "build/station.fs", "build/board-station.json", "build/station-loader.hex",
    "build/Beacon.html", "build/beacon.fs",
    "build/board-beacon.json", "build/beacon-os.json", "build/disc.json", "build/fabric.json",
    "build/beacon.hex", "build/loader.hex", "build/face.hex", "build/icons.hex",
    "build/pens-hd.hex", "build/coast.hex", "build/wallpaper.hex", "build/pointer.hex",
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


def board_image(variant):
    image=BUILD/(variant[1:]+".fs" if variant in ("-beacon","-station") else "genesis"+variant+".fs")
    manifest=json.loads((BUILD/("board"+variant+".json")).read_text(encoding="ascii"))
    for path,sha in manifest["inputs"].items():
        if digest((ROOT/path).read_bytes())!=sha:
            raise ValueError(f"Rebuild the bitstream after changing {path}")
    data=image.read_bytes()
    if digest(data)!=manifest["bitstream"]:
        raise ValueError(f"{image.name} does not match build manifest")
    return parse_fs(data)


def check_board(variant):
    return board_image(variant)[1]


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
    check_media()
    bundle(release_files=set(FILES))
    desktop_bundle()
    check_media()
    desk=check_board("-beacon")
    local=check_board("-station")
    from .station import image,check_image
    check_image(image())
    code=check_board("")
    tv=check_board("-audio")
    # Only the generic FPGA circuit is portable. Never read the private
    # WAD or include outputs of d16.web, dock.web, media builders or replay tests.
    from d16.board import hardware
    cart=parse_fs(hardware().read_bytes())[1]
    if {f for f in FILES if f.startswith("build/d16/")}!={"build/d16/board.json","build/d16/cart.fs"}:
        raise ValueError("Unexpected D16 release data")
    from dock.board import hardware as resident_hardware
    _,_,resident=resident_hardware()
    if {f for f in FILES if f.startswith("build/dock/")}!={"build/dock/board.json","build/dock/dock.fs"}:
        raise ValueError("Unexpected resident release data")
    data = {}
    for path in FILES:
        b = (ROOT/path).read_bytes()
        if path.endswith(".cmd"):
            b = b.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n")
        data[path]=b
    data["START HERE.txt"]=(
        "PROJECT GENESIS  /  BEACON 2, SUNDIVER AND D16\r\n\r\n"
        "Extract the entire archive. The browser simulators work offline.\r\n\r\n"
        "BEACON 2 DESKTOP\r\n"
        "Open build/Beacon.html or Try Beacon.cmd for the 720p simulator.\r\n"
        "On the Tang, power up and look at HDMI. If you see the lighthouse or\r\n"
        "the PC system disc prompt, run only Keyboard and Mouse.cmd.\r\n"
        "With Flash in the lower right, Beacon starts and saves on the Tang.\r\n"
        "At the system disc prompt the PC supplies the desktop and files.\r\n"
        "If you see Sundiver, try Beacon Desktop.cmd for a new session in SRAM.\r\n"
        "Keep the window focused, press F11 and switch to the Tang's input.\r\n"
        "Check Tang USB.cmd tests USB availability without resetting the board.\r\n"
        "F2 enlarges text. Click Sum.gl and press F5. Forge should report 02026.\r\n"
        "F8 or F12 returns from a running program. F1 opens the guide.\r\n"
        "Ctrl+S saves to the active disc. Wait for Saved to Disc before unplugging.\r\n"
        "Copy Tang Files.cmd copies saved local files to a new PC folder.\r\n"
        "The USB desktop uses Beacon Files. The browser has its own disc.\r\n"
        "To rescue the editor with the input window closed, use Save Editor Copy.cmd.\r\n"
        "See docs/desktop.md before starting a different project.\r\n\r\n"
        f"BEACON + D16  /  RESIDENT {resident:04X}\r\n"
        "If D16 is in the dock, run only Keyboard and Mouse.cmd. Press F11.\r\n"
        "Click D16 or press F4 in Beacon. F12 returns to the same desktop.\r\n"
        "F6 and F9 save and restore a checkpoint for the current game only.\r\n"
        "For one-time setup from 55D9, read docs/dock.md before using Resident D16.cmd.\r\n"
        "Your own local shareware 1.9 DOOM1.WAD is required for setup.\r\n"
        "Choose option 5 for an offline browser copy with its own files.\r\n\r\n"
        f"D16  /  TEMPORARY USB CARTRIDGE {cart:04X}\r\n"
        "Supply your own DOOM1.WAD from shareware 1.9. No game data is included.\r\n"
        "Drop it on D16 Simulator.cmd for the browser or D16 on Tang.cmd for USB.\r\n"
        "Save work and close any Tang control window first. D16 uses temporary RAM.\r\n"
        "On the Tang press F11 in the D16 input window, then switch to HDMI.\r\n"
        "WASD moves, the mouse turns, left click fires, E opens doors, P opens the menu.\r\n"
        "Power off to return to the installed startup image. Read docs/d16.md.\r\n\r\n"
        "SUNDIVER AND THE CIRCUIT WORKBENCH\r\n"
        "Open build/Genesis.html in a desktop browser.\r\n"
        "Hold Space to launch and shoot. Arrows move. X activates Nova. Esc opens Beacon.\r\n"
        "Or choose Watch flight on the fresh title screen and take over with a game key.\r\n"
        "Press M for browser effects.\r\n\r\n"
        "TANG NANO 20K\r\n"
        "Run Load HDMI Sound.cmd to play Sundiver with 720p60 video and TV sound.\r\n"
        "Tap either button to launch. Shots fire automatically. Tap both for Nova.\r\n"
        "The title screen is silent. Sound starts when you launch.\r\n"
        "For video only and replaceable cartridges, run Load FPGA.cmd instead.\r\n"
        "Temporary loads last until power off. The Windows launchers require\r\n"
        "Windows, Python 3.11+ and the stock D2XX driver. Close the input windows\r\n"
        "before programming. The original FPGA Controller.cmd is still available.\r\n\r\n"
        "KEYBOARD AND MOUSE\r\n"
        "Run Keyboard and Mouse.cmd with the TV or Workshop image. Use the same\r\n"
        "USB cable. Press F11 before switching to the TV input. Esc or right click\r\n"
        "opens Beacon. Click to select, use the wheel to page, or type into Orbit.\r\n"
        "Switching away from the PC window pauses input. See docs/input.md.\r\n\r\n"
        "OPTIONAL PERMANENT STARTUP\r\n"
        "Read docs/startup.md first. Install just once. Choose one image.\r\n"
        f"Flash Standalone Beacon.cmd (FLASH {local:04X}) boots and saves on the Tang.\r\n"
        f"Flash Beacon.cmd  (FLASH {desk:04X}) starts Beacon at the PC system disc prompt.\r\n"
        f"Flash Startup.cmd (FLASH {tv:04X}) starts Sundiver with TV sound.\r\n"
        "These replace the current startup image. Keep USB power connected\r\n"
        "until verification finishes. Save the backups folder outside this release.\r\n"
        "Restore Startup.cmd needs startup.bin and its matching startup.json.\r\n\r\n"
        "Read docs/play.md and docs/orbit.md for controls and BASIC.\r\n"
        "Follow docs/lab.md to trace a pixel back to its Glimmer code.\r\n"
        "Open Studio to edit Glimmer and rebuild a cartridge. See docs/forge.md.\r\n"
        "After Load FPGA.cmd, use Load Cartridge.cmd to run a .hex file or compile\r\n"
        "a .gl program on the Tang. Load HDMI Sound.cmd restores the game with audio.\r\n"
        "The archive includes the full source, artwork generators and tests.\r\n"
        "See README.md to build it and docs/testing.md to run verification.\r\n"
        "https://github.com/daveManDaveDude/16-bit-computer\r\n"
        f"TV {tv:04X}   Workshop {code:04X}   USB {desk:04X}   Standalone {local:04X}   {len(sim['rom'])} game ROM words\r\n").encode("ascii")
    check_links(data)
    data["SHA256SUMS.txt"]="".join(digest(b)+"  "+p+"\n" for p,b in data.items()).encode("ascii")
    # Keep the previous release readable until the new file has passed
    # every readback. The temporary file must live on the same volume.
    with TemporaryDirectory(dir=output.parent) as folder:
        candidate=Path(folder)/output.name
        with ZipFile(candidate,"w") as z:
            for path,b in data.items():
                z.writestr(ZipInfo("Genesis16/"+path,(2026,12,27,0,0,0)),b,compress_type=ZIP_DEFLATED,
                           compresslevel=9)
        with ZipFile(candidate) as z:
            for path,b in data.items():
                if z.read("Genesis16/"+path)!=b:
                    raise OSError(f"Archive failed readback for {path}")
        candidate.replace(output)
    print(f"Verified {output.name} ({output.stat().st_size:,} bytes), TV {tv:04X}, Workshop {code:04X}, Beacon {desk:04X}, standalone {local:04X}, D16 {cart:04X}, resident {resident:04X}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish",action="store_true",help="write into release/ for the source repository")
    args = ap.parse_args()
    package((ROOT/"release" if args.publish else BUILD)/"Genesis16.zip")
