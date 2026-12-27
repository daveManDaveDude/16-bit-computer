"""Bundle the offline simulator and volatile bitstream in a portable zip."""
import argparse
import hashlib
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from .fpga import ROOT, BUILD
from .tang import read_fs
from .web import bundle


FILES = ["build/Genesis.html","build/genesis.fs","Play Sundiver.cmd","Load FPGA.cmd",
         "Load Cartridge.cmd","build/program.hex","build/forge.hex","tools/disk.py","tools/workshop.py",
         "FPGA Controller.cmd","tools/__init__.py","tools/board.py","tools/pad.py",
         "tools/fpga.py","tools/tang.py","docs/play.md","docs/orbit.md","docs/glimmer.md",
         "docs/forge.md","docs/architecture.md","examples/hello.gl","examples/drift.gl"]
FILES += [str(p.relative_to(ROOT).as_posix()) for folder in ("software","compiler")
          for p in sorted((ROOT/folder).glob("*.gl"))]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(output):
    output.parent.mkdir(exist_ok=True)
    manifest=json.loads((BUILD/"board.json").read_text(encoding="ascii"))
    program=(BUILD/"program.hex").read_text().splitlines()
    sim=json.loads((BUILD/"game.json").read_text(encoding="utf-8"))
    if [int(w,16) for w in program[:len(sim["rom"])]] != sim["rom"]:
        raise ValueError("Simulator ROM differs from the hardware program")
    for path,sha in manifest["inputs"].items():
        if digest((ROOT/path).read_bytes())!=sha:
            raise ValueError(f"Rebuild the bitstream after changing {path}")
    if digest((BUILD/"genesis.fs").read_bytes())!=manifest["bitstream"]:
        raise ValueError("Bitstream does not match build manifest")
    _,code = read_fs(BUILD/"genesis.fs")
    bundle()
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
        "On a Tang Nano 20K use Load FPGA.cmd for volatile SRAM. Requires Windows,\r\n"
        "Python 3.11+ and the stock D2XX driver. Use FPGA Controller.cmd for PC keys.\r\n"
        "Read docs/play.md and docs/orbit.md for controls and BASIC.\r\n"
        "Open Studio to edit Glimmer and rebuild a cartridge. See docs/forge.md.\r\n"
        "After Load FPGA, use Load Cartridge.cmd to run a .hex file or compile a .gl\r\n"
        "program on the Tang. Close FPGA Controller before changing cartridges.\r\n"
        "Source and tests: https://github.com/daveManDaveDude/16-bit-computer\r\n"
        f"USERCODE {code:04X}    {len(sim['rom'])} words\r\n").encode("ascii")
    data["SHA256SUMS.txt"]="".join(digest(b)+"  "+p+"\n" for p,b in data.items()).encode("ascii")
    with ZipFile(output,"w") as z:
        for path,b in data.items():
            z.writestr(ZipInfo("Genesis16/"+path,(2026,12,27,0,0,0)),b,compress_type=ZIP_DEFLATED,
                       compresslevel=9)
    with ZipFile(output) as z:
        for path,b in data.items():
            if z.read("Genesis16/"+path)!=b:
                raise OSError(f"Archive failed readback for {path}")
    print(f"Verified {output.name} ({output.stat().st_size:,} bytes), USERCODE {code:04X}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish",action="store_true",help="write into release/ for the source repository")
    args = ap.parse_args()
    package((ROOT/"release" if args.publish else BUILD)/"Genesis16.zip")
