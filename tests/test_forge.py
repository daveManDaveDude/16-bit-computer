"""Compare native emitter output against the independent assembler-based seed."""
import random
import tempfile
import unittest
from pathlib import Path

from genesis.glimmer import compile_file
from genesis.isa import hex_words
from genesis.machine import Machine
from tools.bootstrap import native
from tools.fpga import ROOT, BUILD


class ForgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(exist_ok=True)
        if not (BUILD / "fabric.json").is_file():
            from tools.build import cartridge
            cartridge()
        cls.tmp = tempfile.TemporaryDirectory(dir=BUILD)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        cls.compiler = cls.folder / "seed.hex"
        cls.compiler.write_text(hex_words(compile_file(ROOT / "compiler/forge.gl").image.words))

    def assemble(self, source):
        entry = self.folder / "main.gl"
        entry.write_text(source, encoding="utf-8")
        seed = compile_file(entry)
        output = native(self.compiler, entry, self.folder / "output.hex")
        self.assertEqual(output["rom"], seed.image.words)
        self.assertEqual(output["used"], seed.used)
        self.assertEqual(output["dataStart"], seed.data_start)
        self.assertEqual(output["symbols"], {k: list(v) for k, v in seed.symbols.items()})
        self.assertTrue(output["locations"])
        for file, line in output["locations"].values():
            self.assertTrue(1 <= line <= len(output["sources"][file]))
        cpu = Machine(output["rom"])
        cpu.frame()
        self.assertTrue(cpu.halted)
        self.assertEqual((cpu.sp, cpu.rp), (0, 0))
        return cpu.stream

    def test_recursive_program(self):
        (self.folder / "math.gl").write_text("""
        include "main.gl" // the visited set must break this cycle
        proc fib(n)
          if n < 2 then
            return n
          end
          return fib(n-1)+fib(n-2)
        end
        proc even(n)
          if n = 0
            return 1
          end
          return odd(n-1)
        end
        proc odd(n)
          if n = 0
            return 0
          end
          return even(n-1)
        end
        """, encoding="utf-8")
        result = self.assemble("""
        include "math.gl"
        include "math.gl" # only once
        var data[size]
        const size = 3*2
        proc main()
          var i, n
          for i = 0 to size-1
            let data[i] = fib(i)
            out(data[i])
          end
          n = 0
          for i = size-1 to 0 step -1
            if even(i)
              continue
            elseif i == 1
              break
            else
              n = n+peek(@data+i)
            end
          end
          if n <> 0
            poke(@data+1,n)
          else
          end
          out(data[1])
          OUT(read("Hi"+1))
          out(read("Hi"))
          out(read("é"))
          out(read(""))
        end""")
        self.assertEqual(result, [0, 1, 1, 2, 3, 5, 7, 105, 72, 233, 0])

    def test_emitter(self):
        # Power-of-two rewrites, runtime helpers, constant folding and precedence.
        rng = random.Random(0x1616)
        ops = "+ - * / % << >> and or xor = != < > <= >=".split()
        body = ["var a, b", "proc main()", "a = 0xffff", "b = 0b101"]
        expected = []
        for num in (0, 1, 2, 16, 32768, 65535):
            for op, answer in zip("*/%", (num * 65535 & 65535,
                                         65535 // num if num else 65535,
                                         65535 % num if num else 65535)):
                body.append(f"out(a {op} {num})")
                expected.append(answer)
        for _ in range(144):
            def term():
                return rng.choice(("a", "b", "(-a)", "0", "not b", "~a", str(rng.randrange(65536))))
            body.append("out(" + " ".join([term(), rng.choice(ops), term(), rng.choice(ops), term()]) + ")")
        body += ["out(sar(a, 16))", "out(ult(b, a))", "out(ugt(a, b))", "end"]
        stream = self.assemble("\n".join(body))
        self.assertEqual(stream[:len(expected)], expected)
        self.assertEqual(len(stream), 165)
        self.assertEqual(stream[-3:], [65535, 1, 1])
