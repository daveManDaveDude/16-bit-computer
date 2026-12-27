"""Original Beacon 2 pixel artwork. Packed once for the ROMs, browser and TV."""
from .font import FONT

# The system pens are shared by the gadgets, type and tiny icons. Wallpaper
# has a separate 16-colour register file, so text always keeps its contrast.
PENS = [
    "101326 19223b 192440 275cc4 254eb2 96caff 126c68 495c77 "
    "9cbbeb bdc5d7 d8deeb fffbf0 b92b33 ff853d ffd259 ffffff",
    "090f1c e5f0ff 0c192d 09675f 8ecbff 12596a 61ebbb b4c6e6 "
    "89e5dc 253754 30476a 16243c ff9081 ff9d60 ffdb71 ffffff",
    "140f21 292031 2b1d32 a73730 9b2722 ffba82 27665b 704947 "
    "ffc38d d8b9a1 eed5af fff0cc ac302b f78234 ffcd5b fffbef"
]
COAST = [
    "14182f 202747 353965 555694 8174b5 b482b1 e79899 ffab79 "
    "ffd58a fff2c0 4c6094 697bb5 9393c6 cb95ad 5e394e 9d564f",
    "091326 111e39 193051 244164 315b81 3f7b95 68a6ab 98dfc5 "
    "b3ffde e5ffed 174261 215170 417894 70afb7 193640 2b6867",
    "21162e 342244 4b2b54 723461 a74762 d74f53 ea7944 ffb343 "
    "ffd56b fff0ad 5e4061 774363 b25358 e2784f 66284a a93c44"
]

# A 7-pixel wide system face, including real ascenders and descenders.
# One hex byte per row. The point of insertion is at column zero of a cell.
TYPE = {
    'A':'1c366363637f63636363', 'B':'7e6363637e636363637e',
    'C':'1e33616060606061331e', 'D':'7c66636363636363667c',
    'E':'7f6060607c606060607f', 'F':'7f6060607c6060606060',
    'G':'1e336160606f6363331f', 'H':'636363637f6363636363',
    'I':'3e0c0c0c0c0c0c0c0c3e', 'J':'1f06060606060666663c',
    'K':'63666c7870786c666363', 'L':'6060606060606060607f',
    'M':'63777f6b6b6363636363', 'N':'6373737b6b6f67676363',
    'O':'1c36636363636363361c', 'P':'7e636363637e60606060',
    'Q':'1c3663636363636b361e03','R':'7e636363637e6c666363',
    'S':'3e6360603e030303633e', 'T':'7e181818181818181818',
    'U':'6363636363636363633e', 'V':'63636363636336361c08',
    'W':'63636363636b6b7f7763', 'X':'636336361c1c36366363',
    'Y':'666666663c1818181818', 'Z':'7f0303060c183060607f',
    '0':'1c366363676b7363361c', '1':'0c1c3c0c0c0c0c0c0c3f',
    '2':'3e630303060c1830607f', '3':'3e6303031e030303633e',
    '4':'060e1e3666667f060606', '5':'7f6060607e030303633e',
    '6':'1e3060607e636363633e', '7':'7f030306060c0c181818',
    '8':'3e6363633e636363633e', '9':'3e636363633f0303063c',
    'a':'0000003e03033f63633f', 'b':'6060607e63636363637e',
    'c':'0000003e63606060633e', 'd':'0303033f63636363633f',
    'e':'0000003e63637f60613e', 'f':'0e1b18187e1818181818',
    'g':'0000003f63636363633f03033e', 'h':'6060607e636363636363',
    'i':'0c0c003c0c0c0c0c0c3f', 'j':'0606001e06060606060606663c',
    'k':'60606063666c78786c66', 'l':'3c0c0c0c0c0c0c0c0c3f',
    'm':'000000767f6b6b6b6b63', 'n':'0000007e636363636363',
    'o':'0000003e63636363633e', 'p':'0000007e63636363637e606060',
    'q':'0000003f63636363633f030303', 'r':'0000006e736060606060',
    's':'0000003e61603e03433e', 't':'0018187e181818181b0e',
    'u':'0000006363636363673b', 'v':'00000063636336361c08',
    'w':'00000063636b6b7f7736', 'x':'00000063361c081c3663',
    'y':'0000006363636363331f03063c', 'z':'0000007f060c1830607f',
    '.':'00000000000000001c1c', ',':'00000000000000001c1c1830',
    ':':'00000018180000001818', ';':'000000181800000018181030',
    '!':'18181818181818001818', '?':'3e636303060c0c000c0c',
    '+':'00000808087f08080800', '-':'00000000007e00000000',
    '=':'000000007f007f000000', '_':'000000000000000000007f',
    '(':'060c1818181818180c06', ')':'30180c0c0c0c0c0c1830',
    '[':'1e18181818181818181e', ']':'3c0c0c0c0c0c0c0c0c3c',
    '/':'030306060c1830306060', chr(92):'60603030180c06060303',
    '<':'0000060c1830180c0600', '>':'000030180c060c183000',
    '*':'0000082a1c7f1c2a0800', '#':'12127f242424247f4848',
    '{':'0e18181830181818180e', '}':'381818180c1818181838',
    '|':'1818181818181818181818', '~':'00000000326c00000000',
    chr(96):'30180000000000000000', '"':'36363600000000000000',
    "'":'18181800000000000000'
}

# Codes 1..31 are drawn in the full cell, without letter spacing. The
# blitter can repeat these to make continuous rules, tracks and frames.
def face():
    result = []
    for code in range(128):
        rows = [0] * 16
        ch = chr(code)
        if ch in TYPE:
            raw = bytes.fromhex(TYPE[ch])
            # Add two body rows to help at TV viewing distances. Keep the
            # ascenders, counters and three-pixel descenders distinct.
            expanded = raw[:3]+raw[2:3]+raw[3:7]+raw[6:7]+raw[7:]
            rows[1:1+len(expanded)] = [v << 1 for v in expanded]
        elif ch in FONT:
            src = bytes.fromhex(FONT[ch])
            for i, j in enumerate((0,1,1,2,3,3,4,5,5,6)):
                rows[3+i] = (src[j]<<2) | ((src[j] & 1)<<1)
        if code == 1: rows = [255 if i in (3,6,9,12) else 0 for i in range(16)]
        if code == 2: rows[8] = 255
        if code == 3: rows[15] = 255
        if code == 4: rows[0] = 255
        if code == 5: rows[4:12] = [255]+[129]*6+[255]
        if code == 6: rows[4:12] = [129,66,36,24,24,36,66,129]
        if code == 7: rows[8:12] = [255,255,255,255]
        if code == 8: rows[4:12] = [255,255,129,129,129,129,129,255]
        if code == 9: rows[6:10] = [24,60,126,255]
        if code == 10: rows[6:10] = [255,126,60,24]
        if code == 11: rows[4:12] = [128,192,224,240,240,224,192,128]
        if code == 12: rows = [0xaa,0x55]*8
        if code == 13: rows = [0x80]*16
        if code == 14: rows = [1]*16
        if code == 15: rows[5:11] = [0x03,0x06,0x8c,0xd8,0x70,0x20]
        if code == 16: rows[5:11] = [0x3c,0x7e,0xff,0xff,0x7e,0x3c]
        if code == 17: rows[4:12] = [3,6,13,27,54,109,219,183]
        if code == 18: rows = [0xc0]*16
        if code == 19: rows = [3]*16
        if code == 20: rows[4:12] = [15,25,255,137,159,129,129,255]
        if code == 21: rows[4:12] = [24,60,126,255,24,24,24,24]
        if code == 22: rows[4:12] = [24,24,24,24,255,126,60,24]
        if code == 23: rows[6:10] = [255]*4
        if code == 24: rows = [1]*16
        if code == 25: rows[4:12] = [24,60,126,219,24,24,24,60]
        if code == 26: rows[4:12] = [0,24,36,66,66,36,24,0]
        if code == 27: rows[5:11] = [0x18,0x3c,0x7e,0xff,0x7e,0x3c]
        if code == 28: rows[4:12] = [0x60,0x70,0x78,0x7c,0x7c,0x78,0x70,0x60]
        if code == 29: rows[1:15] = [255]+[129]*12+[255]
        if code == 30: rows[3:13] = [1,3,7,15,31,63,127,255,255,255]
        if code == 31: rows[3:13] = [128,192,224,240,248,252,254,255,255,255]
        assert len(rows)==16
        result.extend(rows)
    return result


class Pixels:
    def __init__(self, width, height):
        self.w=width
        self.h=height
        self.bits=[0]*(width*height)

    def dot(self, x, y, pen):
        if 0<=x<self.w and 0<=y<self.h:
            self.bits[x+self.w*y]=pen

    def rect(self, x, y, w, h, pen):
        for b in range(y,y+h):
            for a in range(x,x+w):
                self.dot(a,b,pen)

    def line(self, x, y, tx, ty, ink):
        n=max(abs(tx-x),abs(ty-y),1)
        for i in range(n+1):
            self.dot(x+round((tx-x)*i/n),y+round((ty-y)*i/n),ink)

    def poly(self, points, ink):
        for y in range(min(b for a,b in points),max(b for a,b in points)+1):
            cuts=[]
            for (x0,y0),(x1,y1) in zip(points,points[1:]+points[:1]):
                if min(y0,y1)<=y<max(y0,y1):
                    cuts.append(x0+round((x1-x0)*(y-y0)/(y1-y0)))
            for a,b in zip(sorted(cuts)[::2],sorted(cuts)[1::2]):
                self.rect(a,y,b-a+1,1,ink)
        for a,b in zip(points,points[1:]+points[:1]):
            self.line(*a,*b,ink)

    def box(self,x,y,w,h,pen,edge=1):
        self.rect(x,y,w,h,edge)
        self.rect(x+1,y+1,w-2,h-2,pen)


def icons():
    # Each 30 x 36 picture occupies six 10 x 18 cells. Zero lets the face
    # underneath show through. No icon or window drawing is done by the host.
    atlas=[]
    for n in range(16):
        p=Pixels(30,36)
        b,r,l,g=p.box,p.rect,p.line,p.poly
        if n==0:  # Blue floppy, steel shutter and write-protect tab.
            g([(2,5),(23,5),(28,10),(28,31),(2,31)],1)
            g([(3,6),(22,6),(26,10),(26,29),(3,29)],3)
            r(4,6,1,23,4)
            b(7,5,15,11,8)
            r(8,6,12,8,10);r(9,6,2,8,15);r(16,7,3,7,1)
            b(6,18,18,12,11);r(7,19,16,2,12)
            r(9,23,12,1,8);r(9,26,9,1,8);r(25,26,1,2,15)
        elif n in (1,8,9):  # Manuscript and pencil.
            g([(4,3),(19,3),(25,9),(25,32),(4,32)],1)
            g([(5,4),(18,4),(24,10),(24,30),(5,30)],11)
            r(5,4,2,26,15);r(5,30,19,1,8)
            g([(18,4),(24,10),(18,10)],7)
            g([(19,5),(22,8),(19,8)],10)
            for j,w in enumerate([9,13,12,10,13,8]):
                r(8,10+3*j,w,1,3 if j==0 else 7)
            if n==1:
                g([(10,28),(12,21),(25,8),(29,12),(16,25)],1)
                for k in range(1,5):
                    l(12+k,21,25+k-1,9,[0,14,14,13,12][k])
                g([(12,26),(13,22),(15,24)],14)
                l(23,12,26,15,1);l(22,13,25,16,15)
            elif n==9:
                b(12,17,17,12,2)
                for x in (16,23):
                    l(x,20,x-2 if x==16 else x+2,22,5)
                    l(x,24,x-2 if x==16 else x+2,22,5)
                l(21,19,18,26,15)
        elif n==2:  # Forge
            g([(1,19),(28,19),(26,24),(20,25),(19,28),(24,31),(7,31),(11,27),(10,25),(6,24)],1)
            r(3,20,24,1,15);r(5,21,21,2,7);r(12,23,6,6,2);r(12,24,2,4,8)
            g([(4,15),(6,11),(11,11),(17,6),(23,12),(19,16),(14,13),(11,15)],1)
            g([(6,14),(12,11),(17,7),(20,10),(12,13)],10)
            l(9,13,16,9,15);l(17,13,20,11,7)
            for k,c in enumerate([1,13,14,1]):
                l(8+k,2,14+k,9,c)
            for x,y in ((3,10),(9,18),(25,6),(27,15),(4,5),(20,3)):
                r(x,y,2,2,13);p.dot(x,y,14)
        elif n==3:  # Sundiver
            g([(14,2),(19,11),(19,15),(27,25),(28,31),(18,26),(15,33),(11,26),(2,31),(3,25),(10,15),(11,9)],1)
            g([(14,4),(18,13),(18,20),(24,23),(26,29),(17,24),(12,24),(4,29),(7,22),(11,19),(12,11)],11)
            g([(15,6),(18,13),(18,19),(25,26),(16,22)],8)
            g([(12,14),(15,10),(17,15),(16,19),(13,19)],2)
            r(14,13,2,4,4);r(14,13,1,2,15)
            for x in (7,19):
                r(x,20,4,6,12);r(x+1,20,2,4,13)
            r(12,22,6,3,7);r(13,25,4,4,13);r(14,25,2,6,14)
            r(14,25,2,2,15)
        elif n==4:  # Preferences
            b(1,5,28,26,8);r(2,6,25,23,10);r(2,6,25,1,15)
            for x,y,c in ((7,14,3),(15,23,6),(23,11,12)):
                r(x-1,9,2,19,1);r(x+1,9,1,19,15)
                b(x-4,y-3,8,7,c);r(x-3,y-2,6,1,15);r(x-2,y,4,1,11)
        elif n==5:  # Memory scope
            b(2,4,26,23,8);r(3,5,23,20,10);r(4,6,21,1,15)
            b(5,8,20,14,2)
            for x in range(7,24,4): r(x,9,1,12,3)
            r(6,15,18,1,3)
            for x,y,u,v in ((6,16,10,16),(10,16,13,10),(13,10,16,19),(16,19,19,14),(19,14,23,14)):
                l(x,y,u,v,14)
            b(11,26,8,4,7);b(6,29,18,3,8);r(21,23,3,1,6)
        elif n==6:  # Book
            g([(2,8),(21,3),(27,7),(27,29),(7,33),(2,29)],1)
            g([(3,9),(20,4),(25,7),(7,12)],11)
            g([(7,13),(26,8),(26,28),(7,31)],3)
            g([(3,10),(6,13),(6,31),(3,28)],2)
            l(8,13,8,30,4);l(9,13,24,9,5)
            for i,v in enumerate([30,51,51,3,6,12,12,0,12,12]):
                for j in range(6):
                    if v>>(5-j)&1:r(14+j,15+i,1,1,15)
        elif n==7:  # Calculator
            b(4,3,22,30,7);r(5,4,19,27,10);r(5,4,18,1,15);b(7,6,16,7,6)
            for x in (14,17,20):r(x,8,1,3,15)
            for j in range(4):
                for i in range(4):
                    b(7+i*4,15+j*4,4,4,13 if i==3 else 15)
        elif n in (10,11):
            g([(1,9),(4,6),(13,6),(16,9),(27,9),(27,30),(1,30)],1)
            r(2,10,24,18,13);r(4,7,8,4,14)
            b(5,12,21,10,11)
            g([(1,17),(29,17),(26,30),(1,30)],1)
            g([(2,18),(27,18),(25,29),(2,29)],14 if n==10 else 5)
            r(3,18,23,1,15)
        elif n==12:  # Beacon tower
            g([(10,14),(19,14),(23,31),(6,31)],1)
            g([(11,14),(18,14),(21,30),(8,30)],15)
            r(10,19,10,5,12);b(10,8,10,8,14);r(8,15,14,2,1)
            g([(7,8),(14,2),(22,8)],12);r(13,26,3,5,2)
            r(1,11,7,2,14);r(22,11,7,2,14)
        # Three spare sets of tiles for bevelled close, hide, depth,
        # directional arrows, tick boxes and the window size handle.
        for ty in range(2):
            for tx in range(3):
                if n>=13:
                    k=(n-13)*6+ty*3+tx
                    a,c=tx*10,ty*18
                    r(a,c,10,18,10)
                    r(a,c,10,1,15);r(a,c,1,18,15)
                    r(a,c+17,10,1,1);r(a+9,c,1,18,1)
                    r(a+1,c+16,8,1,8);r(a+8,c+1,1,16,8)
                    ch=[6,7,8,20,9,10,16,15,17,11,26,28,6,6,5,15,21,22][k]
                    for y,v in enumerate(face()[ch*16:ch*16+16]):
                        for x in range(8):
                            if v>>(7-x)&1:p.dot(a+1+x,c+y+1,1)
                for j in range(18):
                    for i in range(10):
                        atlas.append(p.bits[(ty*18+j)*30+tx*10+i])
    return atlas


def headland():
    """A 320 x 180 seascape for the underlay. The headland is visible
    alongside the default editor at the right edge of the desktop."""
    p=Pixels(320,180)
    dot,r,l,g=p.dot,p.rect,p.line,p.poly
    value=427
    def rand(n):
        nonlocal value
        value=(value*25173+13849)&65535
        return value*n>>16
    # Shallow colour ramps and intentionally sparse dither.
    for y in range(112):
        for x in range(320):
            t=max(0,y-1)+(16-abs(x-254)//6)
            k=max(4,min(32,(t+3)//4))
            pen,frac=divmod(k,4)
            if ((x+2*y)&3)<frac and (x+y)%2==0: pen+=1
            dot(x,y,min(8,pen))
    for _ in range(150):
        x,y=rand(320),rand(47)
        if y<14 and rand(8)==0:
            r(x-1,y,3,1,4)
            r(x,y-1,1,3,4)
        dot(x,y,9 if rand(5)==0 else 5)
    for y in range(-15,16):
        for x in range(-15,16):
            if x*x+y*y<=219:dot(253+x,85+y,9)
    for x,y,w in [(4,41,61),(93,38,63),(50,28,36),(160,56,74),(211,35,43),
                  (239,60,23),(299,43,43),(2,83,66),(211,83,25),(262,90,34)]:
        shade=min(7,2+y//17)
        for i in range(14):
            a=rand(w)
            b=(w//2-abs(a-w//2))//4
            r(x+a,y-rand(max(1,b)),rand(w//2+1)+4,rand(3)+1,shade)
        r(x-7,y+2,w+13,1,min(8,shade+2))
        r(x+8,y+4,w//2,1,min(8,shade+2))
    for _ in range(21):
        x,y=rand(320),68+rand(34)
        r(x,y,rand(39)+5,1,8)
    # Two island silhouettes behind the strait.
    for start,base,amp,c in [(11,94,8,4),(37,105,4,3)]:
        shift=0
        for x in range(320):
            if rand(4)==0:shift=max(-amp,min(amp,shift+rand(5)-2))
            y=base+shift+max(0,20-abs(246-x)//3)-abs(30-x%60)//5
            r(x,y,1,112-y,c)
    for y in range(112,180):
        r(0,y,320,1,12 if y<120 else 11 if y<131 else 10 if y<148 else 3)
        for _ in range(24):
            x=rand(320)
            r(x,y,1+rand(13),1,13 if y<123 else 12 if y<135 else 11 if y<155 else 10)
        for _ in range(6):
            x=253+rand(y-89)-(y-89)//2
            r(x,y,1+rand(10),1,rand(2)+7 if abs(x-253)>6 else 9)
    r(0,111,320,1,8)
    # The lighthouse, keeper's cottage and waves at the cliff.
    g([(253,122),(261,118),(266,109),(271,108),(276,99),(281,97),
       (285,92),(305,91),(311,94),(320,90),(320,124)],2)
    g([(259,120),(266,109),(271,108),(276,99),(285,92),(304,91),
       (319,95),(304,95),(296,99),(285,99),(277,108),(270,110)],14)
    g([(266,108),(276,99),(285,92),(301,91),(285,95),(277,102)],15)
    for x,y,h in ((308,87,7),(311,84,9),(314,88,6),(318,81,12),(274,95,6)):
        g([(x,y),(x-2,y+h),(x+2,y+h)],1)
    r(282,87,24,6,1);r(298,87,7,5,4);r(298,87,3,5,8)
    g([(295,87),(300,82),(303,82),(308,87)],14)
    r(302,89,2,3,2)
    g([(288,64),(294,64),(298,93),(284,93)],1)
    g([(288,68),(293,68),(296,91),(285,91)],6)
    g([(288,68),(290,68),(289,91),(285,91)],9)
    g([(287,74),(293,74),(294,80),(286,80)],14)
    r(287,74,3,6,12);r(289,86,3,6,1);r(290,69,1,3,2);r(290,81,1,2,2)
    r(284,64,14,2,1);r(286,56,10,8,1)
    r(287,58,8,5,8);r(289,58,4,5,9);r(292,58,1,5,15)
    r(284,62,1,3,1);r(297,62,1,3,1)
    g([(284,56),(290,51),(292,51),(297,56)],1)
    l(286,55,290,52,12);r(291,48,1,5,1);r(291,48,5,2,12)
    for x in range(256,287):
        if (x&3)!=0: dot(x,60,7 if x<277 else 8)
    for a,b in [(248,53),(254,55),(258,50),(302,68),(232,69)]:
        l(a-2,b-1,a,b,2);l(a,b,a+2,b-1,2)
    for _ in range(37):
        x=259+rand(61)
        y=124+rand(7)
        r(x,y,1+rand(12),1,10 if y>127 else 3)
    for x,y in [(244,122),(274,126),(311,131),(281,125),(304,123)]:
        r(x,y,5,1,9)
    # Near shore, copper highlights on the upper edges of the rocks.
    for x in range(320):
        height=min(max(0,47-x//2),48)+max(0,x-254)//2
        if height:
            y=170-height-abs(9-x%19)//2-rand(3)
            r(x,y,1,180-y,1)
            r(x,y,1,rand(3)+1,14)
            if rand(2):r(x,y+rand(9),1,12,0)
    return p.bits


def desktop_art():
    def colours(banks):
        return [int(entry,16) for bank in banks for entry in bank.split()]
    # 01 outline, 10 face, 11 accent. The point of the arrow is (0,0).
    arrow = ["1","11","121","1221","12321","123321","1233321","12333321",
             "123333321","1233333321","12333333321","123333333321","1233333333321",
             "12333322222221","123323211111111","123212321","1221 12321","121  12321",
             "11    12321","1     12321","       121","        1"]
    pointer = [int(c) if c!=" " else 0 for row in arrow for c in row.ljust(16)]
    return dict(face=face(), icons=icons(), wallpaper=headland(),
                pens=colours(PENS), coast=colours(COAST),pointer=pointer)
