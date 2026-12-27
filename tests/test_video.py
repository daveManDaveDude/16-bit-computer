import unittest
from genesis.art import assets
from genesis.isa import hex_words
from genesis import gatevideo
from genesis.machine import Machine
from genesis.video import render
from tools.build import cartridge
from tools.fpga import BUILD,ROOT,run


def digest(pixels):
    total = 0
    for c in pixels:
        total = (((total << 1) & 65535) | (total >> 15)) ^ c
    return total


def video_test(words, mode=0):
    slots = [len(words)//2 | (mode & 3)<<8]
    slots.extend(x | y<<16 for x,y in zip(words[0::2],words[1::2]))
    assert len(slots) <= 256
    (BUILD/"frame.hex").write_text("".join(f"{v:08x}\n" for v in slots+[0]*(256-len(slots))))
    pixels = render(assets(), words, mode)
    gate_pixels = gatevideo.render(assets(), words, mode)
    for i,(a,b) in enumerate(zip(pixels,gate_pixels,strict=True)):
        if a != b:
            raise AssertionError(f"NAND mismatch at ({i%320},{i//320}): {a:04x} vs {b:04x}")
    (BUILD/"pixels.hex").write_text(hex_words(pixels))
    run(["iverilog","-g2012","-s","video_tb","-o","build/video.vvp",
         "rtl/video.v","rtl/display.v","tests/video_tb.v"],"video-compile.log")
    log=run(["vvp","build/video.vvp"],"video-sim.log")
    if f"PASS 921600 pixels, hash {digest(pixels):04x}" not in log:
        raise AssertionError(log)


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program=cartridge()

    def test_title(self):
        m=Machine(self.program.image)
        m.frame()
        video_test(m.front,m.output)

    def test_flight_and_clipping(self):
        m=Machine(self.program.image)
        for k in [0,4,0,4,4,4,4,4,4]:
            m.frame(k)
        m.front.extend([2<<9|507, 0x72fc, 96<<9|314, 0x68ae, 127<<9|302, 0xff02])
        video_test(m.front,3)
