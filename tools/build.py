"""Compile one cartridge and generate common ROMs for all three machines."""
import argparse
from pathlib import Path
import json
from genesis.art import assets
from genesis.glimmer import compile_file
from genesis.isa import disassemble, hex_words
from genesis.machine import Machine
from genesis.nand import processor
from genesis.parts import circuits
from genesis.video import render, png
from .fpga import BUILD, ROOT


def cartridge(source=None):
    source = Path(source) if source else ROOT / "software" / "boot.gl"
    program = compile_file(source)
    art = assets()
    image = program.image
    size = max(2048, 1 << (len(image.words) - 1).bit_length())
    BUILD.mkdir(exist_ok=True)
    (BUILD / "cartridge.asm").write_text(program.asm, encoding="utf-8")
    (BUILD / "cartridge.lst").write_text("\n".join(disassemble(image.words))+"\n",encoding="ascii")
    (BUILD / "program.hex").write_text(hex_words(image.padded(size)), encoding="ascii")
    (BUILD / "config.vh").write_text(f"`define PROGRAM_BITS {size.bit_length()-1}\n")
    for name, values in art.items():
        bits = 4 if name in ("sky","tiles") else 16
        depth = dict(sky=61440, tiles=20480, raster=1024, pens=256)[name]
        words = values + [0]*(depth-len(values))
        path = BUILD / (name+".hex")
        path.write_text("".join(f"{v:0{bits//4}x}\n" for v in words),encoding="ascii")
    manifest = dict(rom=image.words, labels=image.labels, symbols=program.symbols,
                    constants=program.constants, locations=program.locations,
                    dataStart=program.data_start, used=program.used, art=art,
                    sources={f.name:f.read_text(encoding="utf-8").splitlines()
                             for f in sorted(source.parent.glob("*.gl"))})
    (BUILD / "game.json").write_text(json.dumps(manifest,separators=(",",":")), encoding="utf-8")
    graph = processor().export()
    graph["parts"] = {k:v.export() for k,v in circuits().items()}
    (BUILD / "fabric.json").write_text(json.dumps(graph, separators=(",",":")))
    print(f"G16: {len(image.words)} ROM words ({size} physical), {program.used}/4096 static RAM words")
    return program


def previews(p):
    machine = Machine(p.image)
    for frame,keys in enumerate([0,4,0]+[4]*50+[5]*25+[4]*30):
        machine.frame(keys)
        if frame in (0,1,107):
            name = {0:"title",1:"ready",107:"game"}[frame]
            png(BUILD/(name+".png"),render(assets(),machine.front,machine.output),zoom=4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",nargs="?")
    parser.add_argument("--previews",action="store_true")
    args = parser.parse_args()
    program=cartridge(args.source)
    if args.previews:
        previews(program)
