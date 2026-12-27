"""End-to-end checks for the entry point with temporary outputs only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest


class CommandTests(unittest.TestCase):
    def invoke(self, *args, error=False):
        run = subprocess.run([sys.executable, "-m", "genesis", *args],
                             capture_output=True, text=True, timeout=30)
        if error:
            self.assertEqual(run.returncode, 2, run.stderr)
            return run.stderr
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_write_guard(self):
        with TemporaryDirectory() as temp:
            source = Path(temp) / "small.asm"
            source.write_text("halt\n", encoding="ascii")
            for args in (("asm", source, "-o", source), ("run", source, "--png", source)):
                self.assertIn("distinct from the input", self.invoke(*args, error=True))
                self.assertEqual(source.read_text(encoding="ascii"), "halt\n")
            self.assertIn("must be positive", self.invoke("run", source, "--frames", "0", error=True))

    def test_assembler(self):
        with TemporaryDirectory() as temp:
            rom = Path(temp) / "sum.hex"
            self.invoke("asm", "examples/sum.asm", "-o", rom)
            self.assertIn("halt", self.invoke("dis", rom).lower())
            expected = self.invoke("run", rom)
            self.assertIn("OUT 0037", expected)
            self.assertEqual(self.invoke("run", rom, "--gates"), expected)

    def test_gate_image(self):
        with TemporaryDirectory() as temp:
            normal, gates = [Path(temp) / (f + ".png") for f in ("normal", "gates")]
            args = ("run", "examples/hello.gl", "--frames", "5", "--keys", "0,1,2")
            result = self.invoke(*args, "--png", normal)
            self.assertIn("frames=5", result)
            self.assertEqual(self.invoke(*args, "--gates", "--png", gates), result)
            self.assertTrue(normal.read_bytes().startswith(b"\x89PNG"))
            self.assertEqual(normal.read_bytes(), gates.read_bytes())

    def test_colour_latched_until_show(self):
        # A later OUT changes the peripheral port while the previous page
        # remains on screen. HALT leaves that page and its colour mode intact.
        with TemporaryDirectory() as temp:
            source = Path(temp) / "style.asm"
            source.write_text("ldi 1\nout\nshow\nldi 2\nout\nhalt\n", encoding="ascii")
            shown, halted = [Path(temp) / (f + ".png") for f in ("shown", "halted")]
            self.invoke("run", source, "--png", shown)
            for extra in ([], ["--gates"]):
                output = self.invoke("run", source, "--frames", "2", "--png", halted, *extra)
                self.assertIn("OUT 0001 0002", output)
                self.assertEqual(shown.read_bytes(), halted.read_bytes())
