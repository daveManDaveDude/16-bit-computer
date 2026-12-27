"""Independent receiver for the optional 720p60 audio transport."""
from collections import Counter
import unittest
from tools.fpga import BUILD, run

TERC4 = {int(bits, 2):i for i,bits in enumerate((
    "1010011100 1001100011 1011100100 1011100010 "
    "0101110001 0100011110 0110001110 0100111100 "
    "1011001100 0100111001 0110011100 1011000110 "
    "1010001110 1001110001 0101100011 1011000011"
).split())}


def simulate(name, sources):
    run(["iverilog", "-g2012", "-s", name+"_tb", "-o", "build/"+name+".vvp",
         *["rtl/"+s+".v" for s in sources], "tests/"+name+"_tb.v"])
    return run(["vvp", "build/"+name+".vvp"])


def payload(bits):
    """Check each received block, including the eight transmitted parity bits."""
    s=0
    for bit in bits:
        feedback=(s>>7)^bit
        s=((s<<1)&255)^(0xc1 if feedback else 0)
    if s:
        raise ValueError(f"Nonzero BCH syndrome {s:#x}")
    return sum(b<<i for i,b in enumerate(bits[:-8])).to_bytes(len(bits)//8-1,"little")


def receive(words, vs):
    if len(words)!=32:
        raise ValueError("Short packet")
    cells=[[] for _ in range(4)]
    header=[]
    for word in words:
        b,g,r=[TERC4[(word>>n)&1023] for n in (0,10,20)]
        if b&3!=2*vs:
            raise ValueError("Sync changed during data island")
        header.append(b>>2&1)
        for j,cell in enumerate(cells):
            cell.extend((g>>j&1,r>>j&1))
    return payload(header),[payload(cell) for cell in cells]


class SoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run(["node","tests/effects.js"])

    def test_voices(self):
        self.assertIn("PASS 35,000",simulate("effects",["effects"]))

    def test_transport(self):
        self.assertIn("PASS video",simulate("av",["video","effects","av"]))
        self.check_stream()

    def check_stream(self):
        words=[int(s,16) for s in (BUILD/"islands.hex").read_text().splitlines()]
        samples=[int(s[2:],16) for s in (BUILD/"av-pcm.hex").read_text().splitlines()]
        self.assertEqual(len(words),2250*64)
        self.assertEqual(len(samples),2400)
        counts=Counter()
        stamps=[]
        count=0
        for i in range(2250):
            v=(720+i)%750
            vs=725<=v<730
            for offset in (0,32):
                begin=64*i+offset
                head,parts=receive(words[begin:begin+32],vs)
                data=b''.join(parts)
                kind=head[0]
                counts[kind]+=1
                if offset==0:
                    self.assertEqual(kind,2)
                if kind==2:
                    self.assertEqual(offset,0)
                    self.assertIn(head[1],(1,3))
                    self.assertEqual(head[2]&15,0)
                    block=0
                    for j,part in enumerate(parts):
                        if not (head[1]>>j&1):
                            self.assertEqual(int.from_bytes(part,'little'),0)
                            continue
                        pos=count%192
                        if not pos:
                            block|=1<<j
                        status=part[6]
                        stereo=0
                        for ch in (0,1):
                            word=int.from_bytes(part[3*ch:3*ch+3],'little')
                            ctrl=(status>>(ch*4))&15
                            self.assertEqual(word&255,0)
                            self.assertEqual(ctrl&3,0)
                            self.assertEqual((word.bit_count()+ctrl.bit_count())%2,0)
                            c=bytes((4,0,(ch+1)<<4,2,2))+bytes(19)
                            self.assertEqual((ctrl>>2)&1,(c[pos//8]>>(pos%8))&1)
                            stereo=(stereo<<16)|(word>>8)
                        self.assertEqual(stereo,samples[count],f"stereo sample {count}")
                        count+=1
                    self.assertEqual(head[2]>>4,block)
                elif kind==1:
                    stamps.append(i)
                    self.assertEqual(head[1:],bytes(2))
                    for part in parts:
                        self.assertEqual(part[0],0)
                        self.assertEqual(int.from_bytes(part[1:4],"big"),74250)
                        self.assertEqual(int.from_bytes(part[4:7],"big"),6144)
                elif kind in (0x82,0x84):
                    self.assertEqual((sum(head)+sum(data))&255,0)
                    self.assertFalse(any(data[head[2]+1:]))
                    if kind==0x82:
                        self.assertEqual((v,head[1],head[2]),(720,2,13))
                        self.assertEqual(data[1:5],bytes((0x12,0x28,8,4)))
                        self.assertFalse(any(data[5:]))
                    else:
                        self.assertEqual((v,head[1],head[2],data[1]),(721,1,10,1))
                        self.assertFalse(any(data[2:]))
                else:
                    self.assertEqual(head+data,bytes(31))
            self.assertLess(abs(count-16*(i+1)/15),1)
        self.assertEqual(count,len(samples))
        self.assertEqual(counts,{2:2250,0x82:3,0x84:3,1:50,0:2194})
        self.assertEqual(stamps,list(range(2,2250,45)))
        # Ensure the checker actually notices a corrupted data bit with a
        # legal TERC4 representation. Toggle a green bit in subpacket zero.
        broken=words[:32]
        code=broken[10]>>10&1023
        other=next(w for w,val in TERC4.items() if val==TERC4[code]^1)
        broken[10]^=(code^other)<<10
        with self.assertRaisesRegex(ValueError,"BCH"):
            receive(broken,False)
