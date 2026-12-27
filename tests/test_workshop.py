import struct
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import Mock
from pathlib import Path

from tools.board import word_hash
from tools.workshop import Packet, RESPONSE, SECTOR, Volume, Workshop, ZERO, save, words


class WorkshopTests(unittest.TestCase):
    def test_coherent_snapshot(self):
        target = Packet(ZERO, 0, 0, 32777, 8538339, 2, 13, 0x4616)
        fault = replace(target, state=5)
        busy = replace(target, state=6, serial=65535)
        slot = Workshop.__new__(Workshop)
        slot.exchange = Mock(side_effect=[busy, fault, busy, replace(target,sector=1), target, target])
        self.assertEqual(slot.poll(65535), target)
        self.assertEqual(slot.exchange.call_count, 6)
        slot.exchange = Mock(return_value=fault)
        with self.assertRaisesRegex(OSError, "protocol fault"):
            slot.poll(65535)
        slot.exchange = Mock(return_value=replace(target, serial=6))
        with self.assertRaisesRegex(OSError, "Unexpected message"):
            slot.poll(2)

    def test_volume(self):
        with tempfile.TemporaryDirectory() as scratch:
            entry = Path(scratch) / "boot.gl"
            entry.write_bytes(b'include "app.gl"\r\n')
            (entry.parent / "app.gl").write_text("proc main()\nend", encoding="ascii")
            d = Volume(entry)
        self.assertEqual(d.read(1 << 11)[::2].rstrip(b"\0"), b'include "app.gl"\n')
        self.assertEqual(d.read(2 << 11)[::2].rstrip(b"\0"), b"proc main()\nend")
        self.assertEqual(d.read(0)[0], 2)
        self.assertEqual(d.read(4)[::2].rstrip(b"\0"), b"boot.gl")
        self.assertEqual(d.read(8)[::2].rstrip(b"\0"), b"app.gl")
        self.assertEqual(d.read(199 << 11), ZERO)
        for bad in (0, (32 << 11)-1, 256 << 11, -1):
            with self.assertRaises(OSError):
                d.write(bad, ZERO)
        with self.assertRaises(OSError):
            d.write(32 << 11, b"")
        d.write(200 << 11, SECTOR.pack(*range(32)))
        d.write((200 << 11)+1, SECTOR.pack(*range(32, 64)))
        report = [50, 2, 0, 0, 0, 60, 0, 0, 33] + [0]*23
        d.write(255 << 11, SECTOR.pack(*report))
        result = d.result(258)
        self.assertEqual(result.words, list(range(50)))
        self.assertEqual(result.steps, 258)
        report[2:5] = [13, 2, 7]
        d.write(255 << 11, SECTOR.pack(*report))
        with self.assertRaisesRegex(ValueError, "app.gl:7 Forge diagnostic 13"):
            d.result(352)

    def test_wire_format(self):
        values = list(range(0x8040, 0x8060))
        data = SECTOR.pack(*values)
        raw = RESPONSE.pack(data, 17, word_hash(values), 515, 3312, 3, 13, 0x4616)
        bits = int.from_bytes(raw, "little") << 128 | 0x4716 << 112
        self.assertEqual(len(raw), 80)
        self.assertEqual(raw[:4], struct.pack("<HH", values[0], values[1]))
        self.assertEqual(Packet.decode(bits), Packet(data, 17, word_hash(values), 515, 3312, 3, 13, 0x4616))
        for corrupt in (0, bits ^ (1 << 112), bits ^ (1 << 752)):
            with self.assertRaises(OSError):
                Packet.decode(corrupt)

    def test_hex(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "cart.hex"
            save(path, [0, 65535, 0x1234])
            self.assertEqual(words(path), [0, 65535, 0x1234])
            for bad in ("", "12345", "ffff\ng123", "-1", "0000\n"*16385):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    words(path)
