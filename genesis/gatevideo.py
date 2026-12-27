"""Bit-sliced simulation of the Vesper sprite, beam and palette NANDs.

Each bit in a Python integer is a separate pixel. A single pass through the
netlist evaluates all 57,600 logical samples. ROM gathers are ordinary
immutable reads. Ordering of writes matches the line buffer's Z ordering.
"""
from functools import lru_cache
from .parts import circuits

N = 320*180


def pack(words, width):
    data = [bytearray((len(words)+7)//8) for _ in range(width)]
    for i, w in enumerate(words):
        while w:
            bit = w & -w
            data[bit.bit_length()-1][i//8] |= 1 << (i%8)
            w ^= bit
    return [int.from_bytes(b, "little") for b in data]


def unpack(planes, n):
    size = (n+7)//8
    data = [p.to_bytes(size, "little") for p in planes]
    return [sum(((b[i//8] >> (i%8)) & 1) << j for j,b in enumerate(data)) for i in range(n)]


class Lanes:
    """Any combinational circuit can run on one lane per test vector."""
    def __init__(self, name, n):
        self.g = circuits()[name]
        self.n = n
        self.mask = (1 << n) - 1
        self.values = [0,self.mask] + [0]*(self.g.start+len(self.g.gates)-2)

    def set(self, name, value):
        bus = self.g.inputs[name]
        if isinstance(value, int):
            value = [self.mask if value>>i & 1 else 0 for i in range(len(bus))]
        for i,w in zip(bus,value,strict=True):
            self.values[i] = w

    def run(self, begin=0, end=None):
        g, w, mask = self.g, self.values, self.mask
        for i,(a,b) in enumerate(g.gates[begin:end],g.start+begin):
            w[i] = mask ^ (w[a] & w[b])

    def bits(self, name):
        return [self.values[i] for i in self.g.names[name]]

    def words(self, name):
        return unpack(self.bits(name),self.n)


@lru_cache(maxsize=1)
def coordinates():
    x = pack([i%320 for i in range(N)],9)
    y = pack([i//320 for i in range(N)],8)
    beam = Lanes("beam",N)
    beam.set("h",[0,0]+x)
    beam.set("v",[0,0]+y)
    beam.run()
    return x,y,beam.words("sky_address"),beam.words("band")


def render(art, words, mode=0):
    x,y,addresses,bands = coordinates()
    obj = Lanes("object",N)
    obj.set("column",x)
    obj.set("row",y)
    front = [0]*8
    for pos, attr in zip(words[0::2],words[1::2]):
        obj.set("position",pos)
        obj.set("attributes",attr)
        obj.run(0,obj.g.cut)
        enabled = obj.bits("inside")[0]
        if not enabled:
            continue
        if not attr & 32768:
            # Only enabled lanes request a pattern ROM entry. Extract addresses
            # in groups of eight to keep the rest of the line untouched.
            lanes = enabled.to_bytes(N//8,"little")
            source = [v.to_bytes(N//8,"little") for v in obj.bits("pattern")]
            dest = [bytearray(N//8) for _ in range(4)]
            for i,b in enumerate(lanes):
                while b:
                    bit = b & -b
                    addr = sum((1<<k) for k,plane in enumerate(source) if plane[i] & bit)
                    pen = art["tiles"][addr]
                    for j in range(4):
                        if pen>>j & 1:
                            dest[j][i] |= bit
                    b ^= bit
            obj.set("texel",[int.from_bytes(buf,"little") for buf in dest])
        obj.run(obj.g.cut)
        wr = obj.bits("write")[0]
        for i,p in enumerate(obj.bits("pixel")):
            front[i] = (front[i] & ~wr) | (p & wr)
    mixer = Lanes("mixer",N)
    mixer.set("mode",mode)
    mixer.set("pen",front)
    bg = [art["raster"][(row<<4) + art["sky"][addr]] for row,addr in zip(bands,addresses)]
    fg = [art["pens"][index] for index in unpack(front,N)]
    mixer.set("backdrop",pack(bg,16))
    mixer.set("foreground",pack(fg,16))
    mixer.run()
    return mixer.words("colour")
