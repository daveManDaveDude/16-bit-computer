import random
import unittest

from genesis.cells import CellBank, clock, latch, ripple_increment
from genesis.nand import read_bus
from genesis.parts import cell_trace, circuits, evaluate


class CellTests(unittest.TestCase):
    def test_truth_table(self):
        for q in (0,1):
            for d in (0,1):
                for en in (0,1):
                    self.assertEqual(latch(q,d,en,1),d if en else q)
                    self.assertEqual(clock(q,d,1,en),d if en else q)

    def test_nonoverlap_and_delay(self):
        g = circuits()["cells"]
        for q,d in [(0,65535),(65535,0),(0xa5c3,0x3476)]:
            for enable in (True,False):
                start,history,end = cell_trace(q,d,enable)
                self.assertEqual(read_bus(start,g.names["q"]),q)
                seen_transfer = False
                for step in history:
                    for pin,val in step.items():
                        start[pin] = val
                    transfer = read_bus(start,g.names["transfer"])
                    if transfer:
                        self.assertFalse(read_bus(start,g.names["load"]))
                        self.assertEqual(read_bus(start,g.names["master"]),d if enable else q)
                        seen_transfer = True
                    if not seen_transfer:
                        self.assertEqual(read_bus(start,g.names["q"]),q)
                self.assertEqual(start,end)
                self.assertEqual(read_bus(end,g.names["q"]),d if enable else q)
                self.assertEqual(read_bus(end,g.names["q_bar"]),(d if enable else q)^65535)
                self.assertGreater(len(history),5)

    def test_words(self):
        mem = CellBank(12)
        ref = [0]*4096
        rng = random.Random(712)
        for i in range(4096):
            self.assertEqual(mem.select(i),1<<i)
            ref[i] = mem[i] = rng.randrange(65536)
            self.assertEqual(ripple_increment(i),i+1)
        for i in range(0,4096,13):
            ref[i] = mem[i] = 0
        self.assertEqual(mem,ref)
        self.assertEqual(CellBank(12,rom=ref),mem)
        self.assertEqual(ripple_increment(65535),0)
        with self.assertRaises(TypeError):
            CellBank(3,rom=list(range(8)))[3] = 42

    def test_timing_boundaries(self):
        for x in (0,1,1279,1280,1389,1390,1429,1430,1649):
            for y in (0,3,4,719,720,724,725,729,730,749):
                b = evaluate("beam",h=x,v=y)
                self.assertEqual(b["next_h"],(x+1)%1650)
                self.assertEqual(b["next_v"],(y+(x==1649))%750)
                self.assertEqual(b["active"],x<1280 and y<720)
                self.assertEqual(b["hsync"],1390<=x<1430)
                self.assertEqual(b["vsync"],725<=y<730)
                self.assertEqual(b["vblank"],x==0 and y==720)
                self.assertEqual(b["sky_address"],(y//4)*320+x//4)

    def test_debounce(self):
        for old in range(4):
            for new in range(4):
                for n in (0,1,65534,65535):
                    r = evaluate("buttons",pins=new,sync=old,buttons=0,external=4,stable=n)
                    self.assertEqual(r["next_stable"],0 if old!=new else min(65535,n+1))
                    self.assertEqual(r["keys"],4|(64|new if old==new and new and n==65535 else 0))
