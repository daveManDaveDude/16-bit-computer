"""Check the digital link before the Gowin DDR and differential buffers."""
import re
import unittest

from tools.fpga import run
from genesis.gatevideo import Lanes, pack


def simulate(name, source):
    run(["iverilog","-g2012","-s",name+"_tb","-o","build/"+name+".vvp",
         "rtl/"+source+".v","tests/"+name+"_tb.v"],name+"-compile.log")
    return run(["vvp","build/"+name+".vvp"],name+"-sim.log")


class LinkTests(unittest.TestCase):
    def test_tmds_decode(self):
        text = simulate("link","video")
        words = [int(s,16) for s in text.splitlines() if re.fullmatch("[0-9a-f]{3}",s)]
        self.assertEqual(len(words),256*513)
        symbols = iter(words)
        controls = (0x354,0x0ab,0x154,0x2ab)
        bias_in, bias_out, data_in, control, active = [], [], [], [], []
        disparity = 0
        for u in range(256):
            bias_in.append((disparity//2)&63)
            bias_out.append(0)
            data_in.append(u)
            active.append(0)
            control.append(u%4)
            self.assertEqual(next(symbols), controls[u%4])
            disparity = 0
            for v in range(256):
                for expected in (u,v):
                    symbol = next(symbols)
                    bias_in.append((disparity//2)&63)
                    data_in.append(expected)
                    active.append(1)
                    control.append(expected%4)
                    self.assertNotIn(symbol,controls)
                    # A receiver inverts the eight payload bits on bit 9,
                    # then recovers the original byte by adjacent differences.
                    data = (symbol & 255) ^ (255 if symbol & 512 else 0)
                    recovered = data ^ ((data<<1)&255) ^ (0 if symbol & 256 else 254)
                    self.assertEqual(recovered,expected)
                    changes = (data ^ (data>>1)) & 127
                    self.assertLessEqual(changes.bit_count(),3)
                    # TMDS chooses payload polarity against running DC bias.
                    # If either is neutral the two flags must cancel. Minimizing
                    # absolute disparity including the flags would be different.
                    emitted = disparity + 2*symbol.bit_count()-10
                    if disparity == 0 or data.bit_count() == 4:
                        self.assertIn(symbol>>8,(1,2))
                    else:
                        self.assertLess(disparity*((symbol&255).bit_count()-4),0)
                    disparity = emitted
                    bias_out.append((disparity//2)&63)
                    self.assertLessEqual(abs(disparity),8)
        link = Lanes("link",len(words))
        for k,v in dict(byte=data_in,control=control,active=active,bias=bias_in).items():
            link.set(k,pack(v,len(link.g.inputs[k])))
        link.run()
        for name,expected in (("symbol",words),("next_bias",bias_out)):
            for i,(a,b) in enumerate(zip(expected,link.words(name),strict=True)):
                if a != b:
                    self.fail(f"NAND mismatch at symbol {i}, {name} {b} vs {a}")

    def test_serial(self):
        self.assertIn("PASS full UART",simulate("uart","serial"))
