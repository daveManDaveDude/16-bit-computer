"""Paint the Vesper basin into a 4-bit, raster-palette backdrop.

All art is drawn at console resolution. The scenery is ordinary data in the
cartridge. The display hardware has no planet, landscape or game-specific code.
"""
from collections import Counter
from functools import lru_cache
from math import sin, cos, hypot, sqrt
from random import Random

W, H = 320, 180


@lru_cache(maxsize=None)
def rgb(web):
    return tuple(bytes.fromhex(web))


def mix(a, b, t):
    t = min(1, max(0, t))
    return tuple(round(x+(y-x)*t) for x, y in zip(a,b))


def ramp(stops, t):
    for (x, c), (xx, cc) in zip(stops, stops[1:]):
        if t <= xx:
            return mix(rgb(c), rgb(cc), (t-x)/(xx-x))
    return rgb(stops[-1][1])


def pack(c):
    r,g,b = c
    return (round(r*31/255)<<11) | (round(g*63/255)<<5) | round(b*31/255)


def unpack(word):
    r,g,b = word >> 11, (word>>5) & 63, word & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def quantize(pixels):
    """Weighted median cuts followed by three nearest-centroid iterations."""
    def error(a,b):
        return (a[0]-b[0])**2*2 + (a[1]-b[1])**2*3 + (a[2]-b[2])**2
    def average(group):
        total = sum(n for _, n in group)
        return tuple(round(sum(c[k]*n for c,n in group)/total) for k in range(3))
    def priority(group):
        cols = list(zip(*(c for c, _ in group)))
        width, axis = max(((max(col)-min(col))*weight,i)
                          for i,(col,weight) in enumerate(zip(cols,(1.2,1.4,1))))
        return width * sum(n for _,n in group)**.27, axis
    histogram = list(Counter(pixels).items())
    groups = [histogram]
    while len(groups) < 16:
        (spread, axis), idx = max((priority(g), i) for i,g in enumerate(groups))
        if spread == 0: break
        group = sorted(groups.pop(idx), key=lambda v:v[0][axis])
        midpoint = sum(n for _,n in group) / 2
        for i, (_, n) in enumerate(group):
            midpoint -= n
            if midpoint <= 0: break
        pos = min(len(group)-1, i+1)
        groups.extend([group[:pos], group[pos:]])
    pal = [pack(average(g)) for g in groups]
    for k in range(4):
        colours = list(map(unpack,pal))
        buckets = [[] for c in colours]
        index = {}
        for c,n in histogram:
            i = min(range(len(pal)), key=lambda j: error(c,colours[j]))
            index[c] = i
            buckets[i].append((c,n))
        if k < 3:
            pal = [pack(average(g)) if g else p for p,g in zip(pal,buckets)]
    return [index[c] for c in pixels], pal + [0]*(16-len(pal))


def landscape():
    rng = Random(0xDA7016)
    sky = [(0,"070e26"), (31,"12183b"), (63,"2c2558"), (84,"62386c"),
           (100,"b74c76"), (113,"f1726e"), (128,"ffba73"), (140,"ffda89")]
    field = [rgb("000000")]*(W*H)
    def dot(x,y,c):
        if 0 <= x < W and 0 <= y < H:
            field[y*W+x] = rgb(c) if isinstance(c,str) else c
    def bar(x,y,w,h,c):
        for r in range(y, y+h):
            for i in range(x, x+w): dot(i,r,c)

    # Sparse coloured airglow and diagonal veils of gas.
    for y in range(141):
        base = ramp(sky,y)
        for x in range(W):
            v = y + x*.38 + 4*sin(x*.062+y*.108)
            noise = (sin(y*1.3+x*.34)+cos(x*.21-y*.66)+sin(x*.67+y*.8))*.013
            a = .10*max(0,1-abs(v-66)/15) + .12*max(0,1-abs(v-58)/5)
            c = mix(base, rgb("5077cd"), (a+noise)*max(0,1-y/86))
            t = max(0,1-hypot((x-101)*.49,y-133)/56)
            dot(x,y,mix(c, rgb("ffcb83"), t*t*.86))
    for i in range(370):
        x,y = rng.randrange(W),rng.randrange(99)
        k = rng.choice(["496097","594a8a","7480b0","7f5586","364073","ce9cb6"])
        dot(x,y,mix(field[y*W+x],rgb(k),rng.uniform(.25,.85)))
    for x,y in [(11,55),(57,19),(136,42),(273,13),(179,69),(304,62),(114,12),(30,86)]:
        bar(x-1,y,3,1,"5e648e")
        bar(x,y-1,1,3,"8188bd")
        dot(x,y,"eef9ff")

    def planet(cx,cy,r):
        for y in range(max(0,cy-r-6),cy+r+7):
            for x in range(max(0,cx-r-6),min(W,cx+r+7)):
                dx, dy = x-cx,y-cy
                d = hypot(dx,dy)
                if d > r+5: continue
                c = field[y*W+x]
                if d > r:
                    dot(x,y,mix(c,rgb("ffbc91"),(.22 if r>12 else .08)*((r+5-d)/5)**2))
                    continue
                z = sqrt(max(0, r*r-d*d))
                sun = (-dx*.79+dy*.48-z*.33)/r
                band = dy + dx*.26 + z*.16 + .7*sin(.43*dx+dy*.21)
                n = sin(band*.44)*.6 + .45*sin(band*1.74)+.22*cos(band*2.8)
                cs = ramp([(-1,"191c46"),(-.33,"2c2255"),(.14,"51356b"),
                           (.43,"905283"),(.68,"e3878c"),(1,"ffbf87")],sun)
                if r > 10:
                    cs = mix(cs, rgb("ffb985") if n>0 else rgb("151743"), abs(n)*(.08+.08*max(0,sun)))
                edge = (d/r)**24
                cs = mix(cs, rgb("ffdc95") if sun>.25 else rgb("b795ca"), edge*(.31+.63*max(0,sun)))
                dot(x,y,mix(cs, c, .04+.19*(y-cy+r)/(2*r)))
    cx,cy = 248,59
    # The far ring vanishes behind the sphere. Its near half occludes the disk.
    def rings(front):
        for y in range(19,102):
            for x in range(158,320):
                u, v = (x-cx)*.946-(y-cy)*.324, (x-cx)*.324+(y-cy)*.946
                if (v>=0) != front: continue
                d = hypot(u,v*6.4)
                k = int(d)
                if not 47<=k<=82: continue
                opacity = {47:.17,48:.18,49:.24,50:.20,52:.24,54:.27,55:.25,57:.56,
                           58:.64,59:.5,60:.48,61:.45,62:.4,63:.3,64:.5,65:.73,66:.63,
                           67:.55,68:.36,69:.28,70:.42,72:.68,73:.52,76:.28,77:.15,81:.22}.get(k,.03)
                if not front: opacity *= .63
                if u>0: opacity *= .68 if u>41 else .38
                dot(x,y,mix(field[y*W+x],rgb("ffce97" if u<3 else "f4a5a3"),opacity))
    rings(False)
    planet(cx,cy,41)
    rings(True)
    planet(58,64,9)
    # Layered ribbons of cloud and a slivered setting star.
    for n in range(76):
        x,y = rng.randrange(-28,330),rng.randrange(84,128)
        l = rng.randrange(6,55)
        for k in range(rng.randrange(1,4)):
            bar(x+rng.randrange(-7,6),y+k,rng.randrange(l//2,l),1,
                mix(ramp(sky,y),rgb("422467" if n%3 else "ffae7e"),rng.uniform(.10,.42)))
    for y in range(98,139):
        for x in range(65,135):
            d = hypot(x-99,y-121)
            if d<15 and y not in (121,125,129):
                dot(x,y,ramp([(104,"fff8be"),(121,"ffdf84"),(133,"ffa567")],y))
            elif d<31:
                dot(x,y,mix(field[y*W+x],rgb("ffbd72"),.24*(31-d)/16))

    def ridge(anchors, jitter):
        heights = []
        for (x0,y0),(x1,y1) in zip(anchors,anchors[1:]):
            for x in range(x0,x1):
                heights.append(round(y0+(y1-y0)*(x-x0)/(x1-x0)+rng.uniform(-jitter,jitter)))
        return heights

    def mountains(points, dark, light, floor, strength):
        heights = ridge(points,strength)
        for x,top in enumerate(heights):
            lit = heights[max(x-3,0)] < heights[min(x+3,319)]
            if x>99: lit = not lit
            for y in range(top,floor):
                slope = max(0,1-(y-top)/16)
                t = (.30+.54*lit)*slope + rng.choice([0,0,0,.05])
                dot(x,y,mix(rgb(dark),rgb(light),t))
    mountains([(0,107),(12,116),(29,99),(43,113),(56,109),(77,129),(104,132),
               (126,123),(140,127),(163,115),(178,122),(196,106),(213,113),(228,99),
               (247,117),(265,107),(273,110),(301,92),(320,105)],"814776","f1807b",141,1.1)
    mountains([(0,95),(12,105),(24,116),(34,112),(45,126),(63,129),(77,135),(94,137),
               (120,135),(135,128),(148,131),(158,123),(179,131),(193,121),(213,122),
               (222,115),(237,119),(258,106),(281,117),(300,100),(320,95)],
              "422e60","a6567c",142,.9)
    # Lights on the far shore.
    for _ in range(132):
        x = rng.randrange(W)
        h = rng.randrange(2,10)
        bar(x,142-h,rng.randrange(1,5),h,"432e59")
        if rng.randrange(2): dot(x,143-h,"fe9473")
    for y in range(141,180):
        colour = ramp([(141,"a24f7b"),(153,"443c71"),(167,"192c51"),(180,"171b39")],y)
        bar(0,y,W,1,colour)
        for _ in range(27):
            x = rng.randrange(320)
            bar(x,y,rng.randint(2,20),1,mix(colour,rgb("282252"),rng.uniform(.12,.46)))
        for _ in range(6):
            x = int(rng.gauss(99, 8+(y-141)*.57))
            bar(x,y,rng.randint(2,14),1,mix(colour,rgb("ffb777"),rng.uniform(.25,.9)*((180-y)/39)**.6))

    # Dark foreground cutouts leave clear air around the ship.
    islands = ridge([(0,101),(9,114),(17,124),(26,122),(40,141),(56,150),(68,154),
                     (77,171),(103,179),(140,169),(153,170),(176,160),(197,157),(213,151),
                     (228,152),(237,141),(254,144),(272,127),(291,130),(310,112),(320,110)],1.0)
    for x,level in enumerate(islands):
        for y in range(level,H):
            dot(x,y,mix(rgb("10162e"),rgb("393261"),.7*max(0,1-(y-level)/7)))
    for x,base,height in [(5,128,54),(23,147,25),(29,148,32),(276,152,37),(289,137,50),(312,126,28)]:
        bar(x,base-height,1,height,"131932")
        bar(x-2,base-height+17,5,height-17,"131932")
        bar(x-4,base-height+24,9,height-24,"131932")
        bar(x-4,base-height+22,9,2,"2e2a4d")
        bar(x-3,base-height+15,7,2,"292445")
        dot(x,base-height,"ff7659")
        for j in range(3):
            dot(x+(-2 if x>99 else 2),base-height+17+j*2,"e4766c")
    for _ in range(132):
        x = rng.choice([rng.randrange(0,65),rng.randrange(207,320)])
        y = islands[x]+rng.randrange(1,9)
        bar(x,y,rng.choice([1,1,2,3]),1,rng.choice(["248094","48568a","f07b60","ffc275"]))
    return field


def backdrop():
    field = landscape()
    indices, palettes = [], []
    for y in range(0,H,4):
        values, palette = quantize(field[y*W:(y+4)*W])
        indices.extend(values)
        palettes.extend(palette)
    return indices, palettes
