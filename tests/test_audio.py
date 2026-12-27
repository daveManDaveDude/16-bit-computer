"""Independent receiver for the optional 720p60 audio transport."""
from collections import Counter
from struct import Struct
import unittest
from genesis.gatevideo import Lanes, pack
from genesis.art import assets
from genesis.machine import Machine
from genesis.video import render
from tools.build import cartridge
from tools.pad_audio import voice
from tools.fpga import BUILD, run
from tools.hdmi import PROFILES, line

TERC4 = {int(bits, 2):i for i,bits in enumerate((
    "1010011100 1001100011 1011100100 1011100010 "
    "0101110001 0100011110 0110001110 0100111100 "
    "1011001100 0100111001 0110011100 1011000110 "
    "1010001110 1001110001 0101100011 1011000011"
).split())}


def simulate(name, sources, *extra):
    run(["iverilog", "-g2012", "-s", name+"_tb", "-o", "build/"+name+".vvp",
         *extra,*["rtl/"+s+".v" for s in sources], "tests/"+name+"_tb.v"])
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


def receive(words, vs, first=True):
    if len(words)!=32:
        raise ValueError("Short packet")
    cells=[[] for _ in range(4)]
    header=[]
    for character,word in enumerate(words):
        b,g,r=[TERC4[(word>>n)&1023] for n in (0,10,20)]
        if b&3!=2*vs:
            raise ValueError("Sync changed during data island")
        # The D3 marker is outside the BCH-protected header. It is low
        # only on the first character of the entire island (HDMI Fig 5-3).
        if (b>>3) != int(not first or character!=0):
            raise ValueError(f"Bad data island marker at character {character}")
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

    def test_link_switch(self):
        self.assertIn("PASS mode",simulate("switch",["av"]))

    def test_blanking(self):
        # An independent Python source builds wire words from packet fields.
        # Include positive and negative VSYNC edges and the first two visible rows.
        rows=32
        with (BUILD/"blank.hex").open("w") as output:
            print(len(PROFILES),rows,file=output)
            for mode in PROFILES.values():
                print(f"{mode:02x}",file=output)
                for i in range(rows):
                    words=line(mode,i)
                    self.assertEqual(len(words),370)
                    output.write("".join(f"{word:08x}\n" for word in words))
        self.assertIn("PASS ",simulate("blank",["video","effects","av"]))

    def test_controller_pcm(self):
        # The controller's independent, standard-library PCM generator.
        # The last two words in each JS voice vector are left and right.
        raw=(BUILD/"voices.bin").read_bytes()
        stereo=b"".join(raw[i+28:i+32] for i in range(0,len(raw),32))
        self.assertEqual(b"".join(voice(i) for i in range(1,9)),stereo)

    def test_nand_voices(self):
        layout=Struct("<HHIIHHIIHHHH")
        raw=(BUILD/"voices.bin").read_bytes()
        self.assertEqual(len(raw),sum(1<<d for d in (12,12,13,14,14,14,13,15))*layout.size)
        for offset in range(0,len(raw),4096*layout.size):
            data=list(zip(*layout.iter_unpack(raw[offset:offset+4096*layout.size])))
            hw=Lanes("voice",len(data[0]))
            for k,values in zip(("slot","age","phase","pitch","noise","pole"),data[:6]):
                hw.set(k,pack(values,len(hw.g.inputs[k])))
            hw.run()
            for k,words in zip(("next_phase","next_pitch","next_noise","next_pole","left","right"),data[6:]):
                self.assertEqual(hw.bits(k),pack(words,len(hw.g.names[k])),f"{k} at byte {offset}")

    def test_transport(self):
        # Two complete G16 display lists. Flip between the title and
        # gameplay, crossing two vertical boundaries during transmission.
        game=Machine(cartridge().image)
        game.frame()
        title=(game.front.copy(),game.output)
        for key in [4,0]+[4]*50+[5]*25+[4]*30:
            game.frame(key)
        lists=[]
        colours=[]
        for words,mode in ((game.front,game.output),title):
            objects=[p | (a<<16) for p,a in zip(words[::2],words[1::2],strict=True)]
            self.assertLessEqual(len(objects),255)
            lists.extend(objects+[0]*(255-len(objects))+[len(objects)|(mode&3)<<8])
            for px in render(assets(),words,mode):
                r,g,b=px>>11,(px>>5)&63,px&31
                colours.append((r<<19)|(r>>2<<16)|(g<<10)|(g>>4<<8)|(b<<3)|(b>>2))
        (BUILD/"av-lists.hex").write_text("".join(f"{x:08x}\n" for x in lists))
        (BUILD/"av-pixels.hex").write_text("".join(f"{x:06x}\n" for x in colours))
        self.assertIn("PASS video",simulate("av",["video","display","effects","av"]))
        self.check_stream(compact=True)

    def check_stream(self, compact=False):
        words=[int(s,16) for s in (BUILD/"islands.hex").read_text().splitlines()]
        samples=[int(s[2:],16) for s in (BUILD/"av-pcm.hex").read_text().splitlines()]
        self.assertEqual(len(words),(2250+56)*32 if compact else 2250*64)
        self.assertEqual(len(samples),2400)
        counts=Counter()
        stamps=[]
        audio=[]
        count=0
        start=0
        for i in range(2250):
            v=(720+i)%750
            vs=725<=v<730
            pair = not compact or i%45==2 or v in (720,721)
            for offset in ((0,32) if pair else (0,)):
                begin=start+offset
                head,parts=receive(words[begin:begin+32],vs,offset==0)
                data=b''.join(parts)
                kind=head[0]
                counts[kind]+=1
                if offset==0:
                    self.assertEqual(kind,2)
                if kind==2:
                    self.assertEqual(offset,0)
                    self.assertIn(head[1],(1,3))
                    self.assertEqual(head[2]&15,0)
                    audio.append((begin,count,head[1]==3,int(vs)))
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
            start+=64 if pair else 32
            self.assertLess(abs(count-16*(i+1)/15),1)
        self.assertEqual(count,len(samples))
        self.assertEqual(counts,Counter({2:2250,0x82:3,0x84:3,1:50,0:0 if compact else 2194}))
        self.assertEqual(stamps,list(range(2,2250,45)))
        # Drive the independent NAND encoder from PCM and position only.
        # All 72,000 three-lane symbols must match the raw RTL transmission.
        for a in range(0,len(audio),250):
            batch=audio[a:a+250]
            hw=Lanes("island",32*len(batch))
            fields=[]
            expected=[]
            for first,n,two,vs in batch:
                l,r=divmod(samples[n],65536)
                l1,r1=divmod(samples[n+1] if two else 0,65536)
                fields.extend((l,r,l1,r1,int(two),n%192,i,vs<<1) for i in range(32))
                expected.extend(words[first:first+32])
            for k,values in zip(("left","right","left_1","right_1","paired","index","character","sync"),
                                zip(*fields),strict=True):
                hw.set(k,pack(values,len(hw.g.inputs[k])))
            hw.run()
            raw=pack(expected,30)
            self.assertEqual(hw.bits("blue")+hw.bits("green")+hw.bits("red"),raw,
                             f"NAND island symbol at line {a}")
        # Ensure the checker actually notices a corrupted data bit with a
        # legal TERC4 representation. Toggle a green bit in subpacket zero.
        broken=words[:32]
        code=broken[10]>>10&1023
        other=next(w for w,val in TERC4.items() if val==TERC4[code]^1)
        broken[10]^=(code^other)<<10
        with self.assertRaisesRegex(ValueError,"BCH"):
            receive(broken,False)
        # All three corruptions leave the BCH data and sync untouched.
        # One reproduces the 9C7E transmitter's constant-high D3 fault.
        for position in (0,1,32):
            offset=position//32*32
            broken=words[offset:offset+32]
            code=words[position]&1023
            other=next(w for w,val in TERC4.items() if val==TERC4[code]^8)
            broken[position%32]^=code^other
            with self.assertRaisesRegex(ValueError,"island marker"):
                receive(broken,False,offset==0)
