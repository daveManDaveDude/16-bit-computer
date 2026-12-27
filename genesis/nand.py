"""A structural G16 made out of two-input NANDs.

Vectors are little-endian lists of wire numbers. Wires 0 and 1 are the rails.
The read cut splits address generation from execution so that the same graph can
be simulated, rendered interactively or emitted as a flat Verilog proof target.
"""
from collections import defaultdict
from functools import lru_cache
from .cells import CellBank, clock, ripple_increment


class Fabric:
    def __init__(self):
        self.names = {"low": [0], "high": [1]}
        self.inputs = {}
        self.gates = []
        self.common = {}
        self.start = 2
        self.cut = 0
        self.regions = {}

    def port(self, name, width):
        assert not self.gates
        self.inputs[name] = self.names[name] = list(range(self.start, self.start + width))
        self.start += width
        return self.inputs[name]

    def region(self, name):
        self.regions[name] = self.start + len(self.gates)

    def label(self, name, bus):
        self.names[name] = bus
        return bus

    def nand(self, p, q):
        pair = (p, q) if p <= q else (q, p)
        if pair not in self.common:
            self.common[pair] = self.start + len(self.gates)
            self.gates.append(pair)
        return self.common[pair]

    def inv(self, p):
        return self.nand(p, p)

    def both(self, p, q):
        return self.inv(self.nand(p, q))

    def either(self, p, q):
        return self.nand(self.inv(p), self.inv(q))

    def xor(self, p, q):
        same = self.nand(p, q)
        return self.nand(self.nand(p, same), self.nand(q, same))

    def mux(self, select, yes, no):
        return [self.nand(self.nand(select, a), self.nand(self.inv(select), b))
                for a, b in zip(yes, no, strict=True)]

    def reduce(self, f, bits):
        while len(bits) > 1:
            bits = [f(a, b) for a, b in zip(bits[::2], bits[1::2])] + (bits[-1:] if len(bits)%2 else [])
        return bits[0]

    def any(self, bits):
        return self.reduce(self.either, bits)

    def is_value(self, bus, number):
        return self.reduce(self.both, [p if number >> i & 1 else self.inv(p)
                                       for i, p in enumerate(bus)])

    def select(self, default, cases):
        """One-hot select, with default if no case fires."""
        enables = [s for s, _ in cases]
        terms = cases + [(self.inv(self.any(enables)), default)]
        return [self.any([self.both(s, bus[i]) for s, bus in terms])
                for i in range(len(default))]

    def add(self, u, v, carry=0, name=None):
        result, chain = [], [carry]
        for p, q in zip(u, v, strict=True):
            half = self.xor(p, q)
            result.append(self.xor(half, carry))
            carry = self.nand(self.nand(p, q), self.nand(half, carry))
            chain.append(carry)
        if name:
            self.label(name + ".carry", chain)
            self.label(name, result)
        return result, carry

    def shift(self, u, amount, right=False, sign=0):
        for i, select in enumerate(amount):
            n = 1 << i
            shifted = u[n:] + [sign]*n if right else [0]*n + u[:-n]
            u = self.mux(select, shifted, u)
        return u

    def export(self):
        return dict(inputs=self.inputs, names=self.names, start=self.start,
                    gates=self.gates, regions=self.regions, cut=self.cut)


@lru_cache(maxsize=1)
def processor():
    g = Fabric()
    pc = g.port("pc", 14)
    a, x = g.port("a", 16), g.port("x", 16)
    sp, rp = g.port("sp", 5), g.port("rp", 5)
    ir = g.port("ir", 16)
    ram = g.port("ram", 16)
    rom = g.port("rom", 16)
    left, link = g.port("left", 16), g.port("link", 14)
    keys, ticks, aux = g.port("keys", 16), g.port("ticks", 16), g.port("aux", 16)

    g.region("Instruction decoder")
    group = g.label("group", [g.is_value(ir[12:], n) for n in range(16)])
    system = g.is_value(ir[6:], 0)
    op = g.label("op", [g.both(system, g.is_value(ir[:6], n)) for n in range(38)])
    call = g.both(ir[15], ir[14])
    binary = g.both(g.is_value(ir[5:], 0), ir[4])
    flags = {"halt": op[1], "show": op[2], "push": op[3], "put": op[14],
             "sfx": op[15], "out": op[34], "store": g.either(group[3], group[5]),
             "call": call, "binary": binary}
    for name, signal in flags.items():
        g.label(name, [signal])

    g.region("Address unit")
    imm = ir[:12]
    disp = imm + [ir[11]]*4
    seq = g.add(pc, [0]*14, 1, "seq")[0]
    indexed = g.add(x[:12], imm, name="indexed")[0]
    g.label("address", g.mux(g.either(group[4], group[5]), indexed, imm))
    g.label("code_address", g.mux(op[13], a[:14], seq))
    sp_down = g.add(sp, [1]*5, name="stack_index")[0]
    rp_down = g.add(rp, [1]*5, name="return_index")[0]
    g.cut = len(g.gates)

    g.region("Arithmetic")
    inverse = [g.inv(p) for p in a]
    sums = g.add(left, a, name="sum")[0]
    diff, no_borrow = g.add(left, inverse, 1, "difference")
    neg = g.add(inverse, [0]*16, 1, "negative")[0]
    plus_imm = g.add(a, disp, name="immediate_sum")[0]
    g.region("Comparators")
    zero = g.inv(g.any(a))
    equal = g.inv(g.any(diff))
    below = g.inv(no_borrow)
    less = g.xor(below, g.xor(left[-1], a[-1]))
    greater = g.inv(g.either(less, equal))
    tests = g.label("comparisons", [equal, g.inv(equal), less, g.inv(greater), greater,
                                    g.inv(less), below, g.both(no_borrow, g.inv(equal))])
    g.region("Boolean logic")
    logic = [[f(p, q) for p, q in zip(left, a)] for f in (g.both, g.either, g.xor)]
    g.region("Barrel shifter")
    shl = g.label("shift_left", g.shift(left, a[:4]))
    shr = g.label("shift_right", g.shift(left, a[:4], True))
    sar = g.label("arithmetic_right", g.shift(left, a[:4], True, left[-1]))

    g.region("Writeback")
    val = lambda bit: [bit] + [0]*15
    values = [sums, diff, *logic, shl, shr, *map(val, tests), sar]
    alu = g.label("alu", g.select([0]*16, list(zip(op[16:32], values))))
    g.label("next_a", g.select(a, [
        (group[1], imm + [0]*4), (g.either(group[2], group[4]), ram),
        (group[6], plus_imm), (op[4], left), (op[6], x), (op[8], neg), (op[9], inverse),
        (op[10], val(zero)), (op[11], keys), (op[12], ticks),
        (g.either(op[13], op[32]), rom), (op[33], aux), (binary, alu)]))
    g.label("next_x", g.select(x, [(op[5], a), (op[36], g.add(x, [0]*16, 1)[0]),
                                    (op[37], g.add(x, [1]*16)[0])]))
    g.region("Control flow")
    g.label("next_sp", g.select(sp, [(op[3], g.add(sp, [0]*5, 1)[0]),
                                     (g.either(op[4], binary), sp_down)]))
    g.label("next_rp", g.select(rp, [(call, g.add(rp, [0]*5, 1)[0]), (op[7], rp_down)]))
    target = g.add(seq, disp[:14], name="target")[0]
    g.label("next_pc", g.select(seq, [(ir[15], ir[:14]), (op[7], link), (op[35], a[:14]),
                                      (op[32], g.add(seq, [0]*14, 1)[0]),
                                      (g.both(group[7], zero), target)]))
    return g


def read_bus(values, bus):
    return sum(values[p] << n for n, p in enumerate(bus))


def write_bus(values, bus, word):
    for i, p in enumerate(bus):
        values[p] = (word >> i) & 1


def propagate(net, before, after):
    """Transport-delay simulation, one time unit per NAND. Return all transitions.

    Evaluate simultaneous changes together. Equal-length reconvergent paths
    therefore do not create artificial glitches from Python traversal order.
    """
    outputs = defaultdict(list)
    for w, (p, q) in enumerate(net.gates, net.start):
        outputs[p].append(w)
        outputs[q].append(w)
    state = bytearray(before)
    events = []
    changes = {i: after[i] for i in range(2, net.start) if state[i] != after[i]}
    while changes:
        if len(events) > len(net.gates) + 1:
            raise ValueError("Circuit does not settle. Check feedback and clock phases.")
        pending = set()
        for i, val in changes.items():
            state[i] = val
            pending.update(outputs[i])
        events.append(changes)
        changes = {}
        for w in pending:
            p, q = net.gates[w-net.start]
            value = 1 ^ (state[p] & state[q])
            if value != state[w]:
                changes[w] = value
    return events


class GateMachine:
    """Simulate the actual netlist. Storage arrays compress identical latch cells.

    A tick is one retirement. Every control decision, address and data result
    comes from NAND outputs. No instruction decoding occurs in the simulator.
    """
    def __init__(self, image):
        self.net = processor()
        self.wires = bytearray(self.net.start + len(self.net.gates))
        self.wires[1] = 1
        self.rom = CellBank(14, rom=image.padded())
        self.ram, self.stack, self.returns = CellBank(12), CellBank(5), CellBank(5,14)
        self.pc = self.a = self.x = self.sp = self.rp = 0
        self.ticks = self.keys = self.input = self.sound = self.output = self.mode = 0
        self.back, self.front, self.audio, self.stream = [], [], [], []
        self.halted = False
        self.steps = 0

    def get(self, name):
        return read_bus(self.wires, self.net.names[name])

    def set(self, name, value):
        write_bus(self.wires, self.net.inputs[name], value)

    def settle(self, lo, hi):
        w, gates, base = self.wires, self.net.gates, self.net.start
        for i in range(lo, hi):
            p, q = gates[i]
            w[i+base] = 1 ^ (w[p] & w[q])

    def evaluate(self):
        for port in ("pc", "a", "x", "sp", "rp", "keys", "ticks"):
            self.set(port, getattr(self, port))
        self.set("aux", self.input)
        self.set("ir", self.rom[self.pc])
        self.settle(0, self.net.cut)
        self.set("ram", self.ram[self.get("address")])
        self.set("rom", self.rom[self.get("code_address")])
        self.set("left", self.stack[self.get("stack_index")])
        self.set("link", self.returns[self.get("return_index")])
        self.settle(self.net.cut, len(self.net.gates))

    def step(self):
        if self.halted:
            return
        self.evaluate()
        if self.get("store"):
            self.ram[self.get("address")] = self.a
        if self.get("push"):
            self.stack[self.sp] = self.a
        if self.get("call"):
            self.returns[self.rp] = self.get("seq")
        if self.get("put") and len(self.back) < 510:
            self.back.append(clock(0, self.a))
        if self.get("show"):
            self.front, self.back = self.back, []
            self.mode = clock(self.mode, self.output, 3)
            self.ticks = clock(self.ticks, ripple_increment(self.ticks))
        if self.get("sfx"):
            self.sound = clock(self.sound, self.a)
            self.audio.append(self.sound)
        if self.get("out"):
            self.output = clock(self.output, self.a)
            self.stream.append(self.output)
        self.halted = bool(clock(self.halted, self.get("halt"), 1))
        for port, mask in (("pc",16383), ("a",65535), ("x",65535), ("sp",31), ("rp",31)):
            setattr(self, port, clock(getattr(self, port), self.get("next_" + port), mask))
        self.steps += 1

    def state(self):
        return (self.pc, self.a, self.x, self.sp, self.rp, self.ticks, self.sound,
                self.output, int(self.halted))
