import random
import unittest

from genesis.isa import SYS, assemble, disassemble, hex_words
from genesis.machine import Machine
from genesis.glimmer import compile_file
from genesis.nand import GateMachine, propagate, processor
from tools.fpga import BUILD, ROOT, run


def directed():
    yield """ldi 0
      jz next
      halt
next: ldi 7
      st 20
loop: call nested
      addi -1
      st 20
      jz done
      jmp loop
nested: call sub
      ret
sub: ld 20
      ret
done: lit table
      read
      push
      ldi 15
      sar
      put
      out
      sfx
      show
      keys
      push
      input
      xor
      ticks
      push
      pop
      tax
      txa
      incx
      decx
      lit go
      jmpa
      halt
go:   .word 4095
      nop
      halt
table: .word -32768"""
    yield "lit -1\ntax\nldi 9\nstx 1\nld 0\nldx 1\n" + "push\n"*34 + "pop\n"*34 + "halt"
    yield """ldi 12
      st 24
      jmp bottom
again: ld 24
      addi -1
      st 24
bottom: ld 24
      not
      jz again
      halt"""
    rng = random.Random(0xA16)
    edges = [0, 1, 2, 15, 16, 31, 32767, 32768, 65534, 65535]
    lines = []
    for op in SYS[16:32]:
        for left in edges:
            for right in [rng.choice(edges), rng.randrange(65536)]:
                lines += [f"lit {left}", "push", f"lit {right}", op]
    for i in range(100):
        val = rng.randrange(65536)
        lines += [f"lit {val}", "tax", "neg", "inv", f"addi {rng.randrange(-2048,2048)}",
                  "stx 4000", "ldx 4000", f"st {i}", f"ld {i}", "not"]
    yield "\n".join(lines + ["halt"])


def lockstep(image, count=10000, *, gates=True, inputs=None, until_frame=None):
    """Exercise all implementations with exactly the same ROM and sampled inputs."""
    BUILD.mkdir(exist_ok=True)
    m, gate = Machine(image), GateMachine(image) if gates else None
    (BUILD / "case.hex").write_text(hex_words(m.rom))
    with (BUILD / "case.trace").open("w") as f:
        for step in range(count):
            m.keys = inputs(m) if inputs else (step * 17) & 255
            m.input = (step * 381 + 27) & 65535
            ir, data = m.rom[m.pc], m.a
            addr = (ir + (m.x if ir >> 12 == 5 else 0)) & 4095
            store = (ir >> 12) in (3, 5)
            effects = 16*store + 8*(ir==2) + 4*(ir==14) + 2*(ir==15) + (ir==34)
            m.step()
            if gate:
                gate.keys, gate.input = m.keys, m.input
                gate.step()
                if (gate.state() != m.state() or gate.get("store") != store
                    or (store and gate.ram[addr] != m.ram[addr])
                    or gate.get("put") != (ir == 14)):
                    raise AssertionError((step, hex(ir), gate.state(), m.state()))
            fields = [m.keys, m.input, ir, effects, data, addr,
                      m.pc, m.a, m.x, m.sp, m.rp, m.ticks, int(m.halted)]
            f.write(" ".join(f"{value:x}" for value in fields)+"\n")
            if m.halted or (until_frame is not None and m.ticks == until_frame):
                break
    if gate:
        for attr in ("ram", "stack", "returns", "front", "back", "stream", "audio"):
            if getattr(gate, attr) != getattr(m, attr):
                raise AssertionError(f"NAND {attr} mismatch")
    run(["iverilog", "-g2012", "-s", "core_tb", "-o", "build/core.vvp",
         "rtl/cpu.v", "tests/core_tb.v"], "core-compile.log")
    result = run(["vvp", "build/core.vvp"], "core-sim.log")
    if f"RTL matched {m.steps} retirements" not in result:
        raise AssertionError(result[-500:])
    return m


class CoreTests(unittest.TestCase):
    def test_boot_and_launch(self):
        program = compile_file(ROOT / "software" / "boot.gl")
        m = lockstep(program.image, count=150000, until_frame=3,
                     inputs=lambda cpu: (0,4,6)[cpu.ticks])
        self.assertEqual(m.ticks,3)
        self.assertEqual(m.ram[program.symbols["task"][0]],1)
        self.assertGreater(len(m.front),100)
        self.assertLess(len(m.front),510)

    def test_three_machines(self):
        for text in directed():
            img = assemble(text)
            self.assertEqual(img.words, assemble("\n".join(disassemble(img.words))).words)
            self.assertTrue(lockstep(img).halted)

    def test_invalid(self):
        for text in ("ld 4096", "addi 2048", "ldi -1", "jmp 16384", "jmp foo",
                     "z: z: halt", "incx 1", "lit 65536", "call", "jz 3000"):
            with self.assertRaises(ValueError):
                assemble(text)

    def test_delay_simulation(self):
        g = GateMachine(assemble("lit 65535\npush\nldi 1\nadd\nhalt"))
        for _ in range(3):
            g.step()
        before = g.wires.copy()
        g.step()
        events = propagate(processor(), before, g.wires)
        self.assertGreater(len(events), 16)
        for event in events:
            for gate, value in event.items():
                before[gate] = value
        self.assertEqual(before, g.wires)
        self.assertEqual(g.a, 0)
