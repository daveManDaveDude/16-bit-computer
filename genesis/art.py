"""Original console art. One hex digit is a four-bit texel, '.' is transparent."""
from functools import lru_cache
from .font import font_pixels
from .scenery import backdrop, pack, rgb

# The first palette also supplies flat ink to rectangles and terminal glyphs.
PALETTES = [
    "000000 080e21 131c39 27335d 496799 96afd8 d3edff fffaf0 4fffe2 1494b2 ff7662 c33458 ffa845 ffee87 b79bff a3ff84",
    # Fighter — ice and vermilion
    "000000 071128 142041 294777 4775a2 7aaccd abdbed e2f6ff fffdec ffffff 90274e e84142 ff7c3f ffdd58 1ed7ef caffff",
    # Bronze, amethyst and jade squadrons
    "000000 190d28 411832 722145 af3244 e44a3c fc7632 ffa94b ffe486 fff7c6 042239 075675 06acd0 12fff7 afffff ffffff",
    "000000 110929 2a1152 571c78 7c32ac b342c4 d96ee0 f59aff ffcfff ffffff 451235 b62b53 ff6446 ffc941 fff58a ffffff",
    "000000 071228 0c2442 064869 09678a 008996 0bbca4 37dfbb 84ffdb edfff4 52195b bb306b ff648b ffac51 fffb93 ffffff",
    # Sparks
    "000000 331337 7f254e b83451 e54242 f66936 ff9638 ffc842 ffe976 ffffbe f06055 ff9944 ffd34c ffe79e fff9e0 ffffff",
    # Steel and cyan defence field
    "000000 08112e 121e48 29316d 34539f 2779c2 1ebaea 37efff 9bfaff ffffff 0c4052 008878 15caa1 3cffcc c0ffed ffffff",
    # Pyrite
    "000000 200f32 3c1e42 753853 995244 bf703e e59748 ffb155 ffdf86 ffffdd 004169 007ec7 25bbff 59e9ff adfffe ffffff",
    # Projectiles, plasma
    "000000 290c2a 581245 961049 d91551 fb3063 ff5250 ff974f ffd182 ffffcd 861c37 ff2457 ff4b5e ff9880 ffc8a9 ffffff",
    "000000 061738 0f2659 045386 157ade 02a6ff 39d4ff 64faff a6ffff ffffff 094877 22beff 48f4ff 78fcff aaffff ffffff",
    # White-hot silhouette for hit flashes
    "000000 5b254a e36a56 ffa762 ffcc7a ffe184 fff4a1 fffbc8 ffffff ffffff fff6dd fffbda ffffea ffffff ffffff ffffff",
    # Logo
    "000000 090e26 251640 5a214e 9f2850 d73847 fc5d3f ff833d ffaa44 ffd459 fff692 fffff2 32618c 6fbec5 b4f4ef ffffff",
    # Additional armour colours
    "000000 141035 292261 4630a0 5560d9 608efe 79b8ff 94dcff c0faff ffffff 681357 db3a6b ff6956 ff9e35 fffb62 ffffff",
    "000000 220b18 31192e 651546 902344 cb2c57 e84c70 fc6281 ff9ca7 fffbe2 222246 4a4086 7e7ad9 839eff a7daff ffffff",
    "000000 0b1a26 163847 1c5340 147e56 2eb558 77dc59 a4f76b edfe83 fdffcc 112c6f 284c9f 4778e1 5fb3ff c1ecff ffffff",
    "000000 16182e 232b48 364267 526189 6d80aa 8ba8c5 b5d4e6 dcfbfe ffffff 552b5b 8c3e7a bf65a6 e08abe fdc1dc ffffff",
]


def logo(tiles):
    """A cut-metal wordmark, slanted baselines, pinstripes and an extruded rim."""
    letters = {
        "S":[".######","#######","##.....","######."," .######".strip(),".....##","#######","######."],
        "U":["##...##"]*6+["#######",".#####."],
        "N":["##...##","###..##","####.##","#######","##.####","##..###","##...##","##...##"],
        "D":["######.","#######"]+["##...##"]*4+["#######","######."],
        "I":["###"]*8,
        "V":["##...##"]*4+["##...##",".##.##.",".#####.","..###.."],
        "E":["#######","#######","##.....","######.","######.","##.....","#######","#######"],
        "R":["######.","#######","##...##","#######","######.","##.##..","##..##.","##...##"],
    }
    field = [[0]*192 for _ in range(32)]
    face = set()
    x0 = 3
    for ch in "SUNDIVER":
        glyph = letters[ch]
        for row, bits in enumerate(glyph):
            for i, v in enumerate(bits):
                if v == ".": continue
                for dy in range(3):
                    for dx in range(3):
                        y = 2+row*3+dy
                        x = x0+3*i+dx+(25-y)//3
                        face.add((x,y))
        x0 += len(glyph[0])*3+3
    for dy,colour,pad in [(4,1,2),(3,2,1),(2,3,1),(1,1,1),(0,1,1)]:
        for x,y in face:
            for sy in range(-pad,pad+1):
                for sx in range(-pad,pad+1):
                    field[y+dy+sy][x+sx] = colour
    for x,y in face:
        c = (11,11,10,10,10,10,9,9,9,9,8,8,6,6,6,6,7,7,7,8,8,8,9,10)[y-2]
        if (x,y-1) not in face: c = 15 if y<14 else 9
        elif (x,y+1) not in face: c = 5
        elif (x+1,y) not in face: c = max(4,c-2)
        elif (x-1,y) not in face: c = min(11,c+1)
        elif y==13: c = 10
        field[y][x] = c
    for i in range(24):
        tiles[40+i] = [field[(i//12)*16+y][(i%12)*16+x] for y in range(16) for x in range(16)]


def atlas():
    tiles = [[0]*256 for i in range(64)]
    def stamp(index, data, mirror=True, x=0, y=0):
        rows = data.split()
        for i, line in enumerate(rows,y):
            if mirror: line += line[::-1]
            assert i<16 and len(line)+x<=16, (index,i,line)
            for j,p in enumerate(line,x):
                tiles[index][i*16+j] = int(p,16) if p!="." else 0

    # The two thruster frames of the pilot's skimmer.
    fighter = """
        .......1 ......17 ......18 .....175 .....17e ....117f .1..157e .81.6754
        .71168cb 175675ba 16777c76 15644b34 1432111e .11de..d"""
    stamp(0, fighter+" ...ca..c ........")
    stamp(1, fighter+" ...cd..d ...b...b")
    # Fork-wing scout. A central eye and two oscillating wing tips.
    for n in range(2):
        stamp(2+n, ("""
        ........ .1...... .61..... .841.... .851..11 16811786
        15877752 .15642aa ..143bcc ...13cff ..164bcd .1611354 .41..172 ....1...""" if not n else """
        ........ ........ ........ ......11 .....178 ...11765
        .1177752 165642aa 17843bcc .1633cff .1514bcd .41.1354 .1.1.172 ...5...."""))
    # A jelly with iridescent tentacles.
    dome = """
        ........ .......1 .....168 ....1768 ...17654 ..1865ab ..175acf
        .1764bfd .1553bcc ..142133 ...16455"""
    stamp(4, dome+" ..163.14 .14..16. .5..5.1. ..1..4..")
    stamp(5, dome+" ...13.15 ...51.14 .14.1..1 15...5..")
    # Interceptor with opening side pontoons.
    stamp(6, """
        ........ .11..... .561.11. .781.68. .6711551 16546874 14557554
        13754abb .1453bdf ..152bcc ..161233 .151.165 .1....14 ......1.""")
    stamp(7, """
        ........ ........ ....111. 11..187. 681.1651 17646874 14557554
        .1754abb ..453bdf ...52bcc ..161233 ..51.165 ..1..514 .....1..""")
    # Escort / collector craft and its flashing beacon.
    scout = """
        ........ ........ .....111 ....1687 ...178bb ..176abc .1456677
        13677888 16543333 .1122bcb ..133222 ...11111 ....4..4"""
    stamp(8,scout)
    stamp(9,scout.replace("bcb","dfd").replace("..4..4","..7..7"))
    # Modular boss, inner half and outer wing. Mirror each at the other end.
    stamp(10, """
        ............1111 .........1115667 .......116777888 ......1677666555
        .....17655444433 ...11765433aabbb ..1865422abcccdd .1876552abcdddee
        17667852abcdeeff 145657732abcdeee 1344456723abbccd .112334555311aaa
        ...1133223456655 .....1112bcd3566 .......11ba11223 .........11..113""",False)
    stamp(11, """
        11.............. 171............. 1881............ 17871...........
        157861.......111 .156751....11687 .145675111167655 ..13456777876431
        ...1334456543211 ....11333322111. ......1112221111 ........11233156
        ..........115678 ...........16865 ..........175411 ..........111...""",False)
    # Centered shots, all coordinates are top left.
    stamp(12,".3. 585 6f6 7f7 7f7 6e6 5c5 3a3 .2.",False,7,0)
    stamp(13,".3. .6. 5c5 6d6 7f7 8f8 686 .5.",False,7,0)
    # Celestial mine and four blast cels.
    stamp(14,".......7 ...5...4 ....5.14 .....157 ..13578a ...168cf ..468eff 7348ffff ...168ef ..1357ce ....14bb ....5.15 ...5...4 .......7",y=1)
    for stage in range(4):
        from math import hypot, atan2, sin
        for y in range(16):
            for x in range(16):
                u,v=x-7.5,y-7.5
                d = hypot(u,v)+sin(atan2(v,u)*8+stage*.4)*1.25
                d += ((x*7+y*11+x*y)%9-4)*.21
                if d < 3.7+stage*1.8 and d > stage*2.8-3:
                    tiles[15+stage][16*y+x] = max(2,min(15,int(15-1.25*d-stage)))
    stamp(19,"...1..1.. ..181181. .1ff88f81 .18888881 ..188881. ...1881.. ....11...",False,0,0)
    stamp(20,".......1 ......17 .....178 ....1787 ...17876 ..1787c6 .1787cdc .1776cfc .1566cdc ..1456c6 ...14566 ....1345 .....134 ......13 .......1")
    stamp(21,"...7... ...7... ..797.. 779f977 ..797.. ...7... ...7...",False)
    stamp(22,"....1111 ..117888 .1787654 17875433 165432aa 14322abc 13111111 11......")
    stamp(23,"....1111 ..117838 .1787.54 1787..33 165..2aa 14322ab. 1311111. 11......")
    stamp(24,"....1777 ..16deee .1de7765 1ef67654 1c5432aa 14322abc 13111111 11......")
    stamp(25,".6. 696 .6.",False)
    stamp(26,"..b.. .bdb. .cfc. 6efe6 7fff7 6efe6 .cfc. .bdb. ..b..",False,6,0)
    stamp(27,"..77.... .7887... 67ef87.. .7887... ..77....",False)
    # Winged medal, cursor, HUD chevrons, shield icon and pickups.
    stamp(28,"1....... 771...11 68771168 1678876b .15678bf ..1346bd ....1467 .....134 ......13 .......1")
    stamp(29,"71...... 871..... 9871.... f9871... 9871.... 871..... 71......",False)
    stamp(30,"1777... .1777.. ..1777. ...1777 ..1777. .1777.. 1777...",False)
    stamp(31,"...11... .176671. 17666671 16555561 14533541 .134431. ..1331.. ...11...",False)
    stamp(32,"....1111 ...16788 ..174321 .17321cc 17531cee 1741ceff 1651cffc 1541cefc 14531cee .14531cc ..145323 ...14555 ....1111")
    stamp(33,"......11 .....178 ....1675 ...17653 ..17654c .17554ce 17543cef 16543cef .15444ce ..14454c ...13353 ....1135 ......11")
    stamp(34,"..15.. ..16.. .1771. .1881. 173371 16..61",False)
    stamp(35,"....1... ...171.. ..17871. .1788871 178fff87 .1788871 ..17871. ...171..",False)
    stamp(36,"11111111 18888881 18655681 18533581 18533581 18655681 18888881 11111111",False)
    stamp(37,"......1. ....111. ..11781. .167871. .178871. ..11781. ....111. ......1.",False)
    stamp(38,".111111. 17888871 18888761 17666651 .111111.",False)
    # Beacon arrow. Its hot spot is the first texel, including at (0,0).
    stamp(39,"1 171 1771 17771 177771 1777771 17777771 177777771 1777111111 171171 11.171 1...171 ....171 .....1",False)
    logo(tiles)
    return sum(tiles,[]) + font_pixels()


@lru_cache(maxsize=1)
def assets():
    sky, raster = backdrop()
    pens = [pack(rgb(c)) for group in PALETTES for c in group.split()]
    assert len(pens) == 256
    return dict(sky=sky, raster=raster, tiles=atlas(), pens=pens)
