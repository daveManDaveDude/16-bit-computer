import random
import unittest

from genesis.glimmer import compile_source, CompileError
from genesis.machine import Machine
from tests.test_core import lockstep


class LanguageTests(unittest.TestCase):
    def test_forge_reserved_words(self):
        for name in ("step", "THEN", "wHiLe", "and", "else", "let"):
            with self.assertRaisesRegex(CompileError, "expected a name"):
                compile_source(f"proc count({name})\nend\nproc main()\nend\n")

    def test_arrays_calls_and_recursion(self):
        p = compile_source("""
        const count = 3 * 2
        var data[count], n
        proc fib(i)
            if i < 2 then
                return i
            end
            return fib(i-1) + fib(i-2)
        end
        proc main()
            var i, k
            for i = 0 to count - 1
                data[i] = fib(i)
                out(data[i])
            end
            k = count
            while k
                k = k - 1
                if k = 3
                    continue
                elseif k = 0
                    break
                else
                    out(peek(@data + k))
                end
            end
            out(read("OK" + 1))
            put((1+2*3)<<4)
            put(0xf00d)
            show()
        end
        """)
        m = lockstep(p.image, until_frame=1)
        self.assertEqual(m.stream, [0,1,1,2,3,5,5,3,1,1,75])
        self.assertEqual(m.front, [112,0xf00d])
        self.assertTrue(p.locations)
        self.assertIn("fib.i", p.symbols)

    def test_unsigned_arithmetic(self):
        p = compile_source("""
        var a,b
        proc main()
            while 1
                out(a*b)
                out(a/b)
                out(a%b)
                show()
            end
        end
        """)
        m = Machine(p.image)
        rng = random.Random(911)
        pairs = [(0,0),(65535,0),(0,1),(1,2),(65535,32768),(65535,65535)]
        for a,b in pairs + [(rng.randrange(65536),rng.randrange(65536)) for _ in range(256)]:
            m.ram[0:2] = [a,b]
            m.frame()
            self.assertEqual(m.stream[-3:], [a*b & 65535, a//b if b else 65535, a%b if b else a])

    def test_diagnostics(self):
        for bad in ("out(1", "mystery()", "out(x)", "var a[4097]", "break", "foo = 1",
                    "out(0x10000)", "out(3 ? 5)", "keys(0)", "var nums[2]\nnums[2] = 0"):
            with self.subTest(bad=bad), self.assertRaises(CompileError):
                compile_source(f"proc main()\n{bad}\nend\n")
