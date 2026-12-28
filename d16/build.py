"""Assemble a local bare metal cartridge with the project's Glimmer toolchain."""
import argparse
import json
import struct
from pathlib import Path

from genesis.glimmer import Compiler, Parser, lex
from genesis.nand import processor
from genesis.parts import circuits
from .assets import Media, WORK, ROOT

HERE=Path(__file__).resolve().parent
ROM_AT=0x700000


class Cartridge(Compiler):
    """Inline G16 assembly for the external memory, multiply and ray devices."""

    def __init__(self,media):
        super().__init__()
        self.constants.update(("pic_"+n.lower(),v) for n,v in media.pics.items())
        self.constants.update(("snd_"+n.lower(),v) for n,v in media.samples.items())
        self.constants.update(("flat_"+n.lower(),v) for n,v in media.flats.items())

    def call(self,node):
        name,args=node.pos.text,node.args
        if name in ("store_ram","restore_ram"):
            if args:
                raise node.pos.error(name+" takes no arguments")
            # X-only loops. Restoring all 4096 words overwrites even our
            # own variables, so no temporary or counter may live in RAM.
            loop=self.label("copy")
            def words(*values):
                for w in values:
                    self.emit(f".word 0x{w:04x}")
            words(0x1000,0x0005)  # LDI 0, TAX
            self.mark(loop)
            if name=="store_ram":
                words(0x4000,0x000e)  # LDX 0, PUT
            else:
                words(0x0021,0x5000)  # INPUT, STX 0
            words(0x0024,0x0006,0x0003,0x0020,0x1000,0x0018,0x7001)
            self.emit("jmp "+loop)
            return
        if name=="sfx" and len(args)==1:
            skip=self.label("quiet")
            self.emit(f"ld {self.globals['muted'][0]}")
            self.emit("not")
            self.emit("jz "+skip)
            super().call(node)
            self.mark(skip)
            return
        if name not in ("addr","rd","port","fx","mag"):
            return super().call(node)
        if len(args)!={"addr":2,"rd":2,"port":1,"fx":3,"mag":1}[name]:
            raise node.pos.error("wrong number of arguments for "+name)
        if name=="mag":
            positive=self.label()
            self.expr(args[0])
            self.emit("tax")
            self.emit("push")
            self.load(0)
            self.emit("lt")
            self.emit("jz "+positive)
            self.emit("txa")
            self.emit("neg")
            self.emit("tax")
            self.mark(positive)
            self.emit("txa")
            return
        if name=="port":
            self.expr(args[0])
            self.emit("out")
        elif name=="fx":
            shift=self.require_const(args[2])
            if shift>16:
                raise node.pos.error("multiply shift outside 0..16")
            self.expr(args[0])
            self.emit("push")
            self.expr(args[1])
            self.emit("push")
            self.load(256+shift)
            self.emit("out")
            self.emit("pop")
            self.emit("put")
            self.emit("pop")
            self.emit("put")
        else:
            self.expr(args[1])
            self.emit("push")
            self.expr(args[0])
            self.emit("out")
            self.emit("pop")
            self.emit("put")
            if name=="addr":
                return
        self.emit("input")


def assemble(media):
    files=sorted(HERE.glob("*.gl"))
    ast=Parser(t for file in files for t in lex(file.read_text(encoding="utf-8"),file.name)).parse()
    return Cartridge(media).compile(ast)


def build(path=None):
    media=Media(path)
    code=assemble(media)
    media.write()
    rom=code.image
    (WORK/"program.bin").write_bytes(struct.pack("<16384H",*rom.padded()))
    (WORK/"program.asm").write_text(code.asm,encoding="utf-8")
    data=dict(rom=rom.words,symbols=code.symbols,labels=rom.labels,used=code.used)
    (WORK/"program.json").write_text(json.dumps(data,separators=(",",":")))
    net=processor().export()
    net["parts"]={k:v.export() for k,v in circuits().items()}
    (WORK/"fabric.json").write_text(json.dumps(net,separators=(",",":")))
    print(f"G16 program {len(rom.words):,} / 16,384 words, RAM {code.used:,} / 4,096 words.")
    return media,code


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wad",type=Path)
    build(parser.parse_args().wad)
