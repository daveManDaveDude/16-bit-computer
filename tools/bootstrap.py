"""Build Glimmer with Glimmer, then build the actual game from the result."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from genesis.glimmer import compile_file
from genesis.isa import hex_words
from .fpga import BUILD, ROOT


def native(compiler,source,target):
    metadata = target.with_suffix(".json")
    subprocess.run(["node","tools/native.js",str(compiler),str(source),str(target),str(metadata)],
                   cwd=ROOT,check=True)
    return json.loads(metadata.read_text(encoding="utf-8"))


def compare(name, program, result):
    for i,(a,b) in enumerate(zip(program.image.words,result["rom"],strict=True)):
        if a!=b:
            loc = program.locations.get(i,["runtime",0])
            raise AssertionError(f"{name} {loc} at {i:04x}: expected {a:04x} got {b:04x}")
    for key, expected in (("used",program.used),("dataStart",program.data_start),
                          ("symbols",{k:list(v) for k,v in program.symbols.items()})):
        if result[key]!=expected:
            raise AssertionError(f"{name} mismatch in {key}")
    binary = b"".join(w.to_bytes(2,"little") for w in result["rom"])
    print(f"PASS {name}: {len(binary)//2} words, SHA-256 {hashlib.sha256(binary).hexdigest()}",flush=True)


def bootstrap():
    if not (BUILD/"fabric.json").exists():
        from .build import cartridge
        cartridge()
    source = ROOT/"compiler/forge.gl"
    seed = compile_file(source)
    initial = BUILD/"forge.seed.hex"
    first = BUILD/"forge.stage1.hex"
    second = BUILD/"forge.stage2.hex"
    initial.write_text(hex_words(seed.image.words),encoding="ascii",newline="\n")
    compare("stage 1",seed,native(initial,source,first))
    compare("stage 2",seed,native(first,source,second))
    if not initial.read_bytes()==first.read_bytes()==second.read_bytes():
        raise AssertionError("Bootstrap output was not byte-identical")
    game = ROOT/"software/boot.gl"
    compare("Sundiver + Beacon",compile_file(game),native(second,game,BUILD/"boot.native.hex"))
    for name,entry in (("loader","firmware/loader.gl"),("desktop","desktop/main.gl")):
        path=ROOT/entry
        compare(name,compile_file(path),native(second,path,BUILD/(name+".native.hex")))
    return second


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,nargs="?",help="also compile this .gl file with stage 2")
    args=parser.parse_args()
    compiler=bootstrap()
    if args.source:
        compare(args.source.name,compile_file(args.source),
                native(compiler,args.source.resolve(),BUILD/"custom.native.hex"))
