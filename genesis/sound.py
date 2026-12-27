"""NAND models of a voice update and a two-channel PCM island character."""
from .nand import Fabric
from .parts import bits


def signed(bus, width):
    return bus + [bus[-1]] * (width-len(bus))


def shr(bus, n):
    return signed(bus[n:], len(bus))


def voice():
    """One complete slot update, unrolling the eight shift/add clocks."""
    g=Fabric()
    slot=g.port("slot",3)
    age=g.port("age",15)
    phase=g.port("phase",24)
    pitch=g.port("pitch",20)
    noise=g.port("noise",16)
    pole=g.port("pole",16)

    g.region("Pitch sweep")
    enabled=[g.is_value(slot,i) for i in range(8)]
    slide=g.label("slide",g.select([0]*20,[(en,bits(d,20)) for en,d in
                  zip(enabled,(-88,-29,-6,-3,9,17,47,-3))]))
    g.add(phase,pitch+[0]*4,name="next_phase")
    g.add(pitch,slide,name="next_pitch")
    ramp=phase[15:22]+[g.inv(phase[22])]
    triangle=g.label("triangle",[g.xor(w,phase[23]) for w in ramp])

    g.region("Noise filter")
    sequence=noise
    for _ in range(8):
        bit=g.reduce(g.xor,[sequence[i] for i in (15,13,12,10)])
        sequence=[bit]+sequence[:-1]
    g.label("next_noise",sequence)
    diff=g.add(shr(noise,1),[g.inv(w) for w in pole],1,"error")[0]
    change=g.select(shr(diff,4),[(enabled[1],shr(diff,1)),(enabled[2],shr(diff,2))])
    g.add(pole,change,name="next_pole")
    hit=g.add(pole[8:],shr(triangle,2))[0]
    impacts=g.any(enabled[1:4])
    wave=g.label("wave",g.select(triangle,[(enabled[0],shr(triangle,1)),
                 (impacts,hit),(enabled[5],phase[16:])]))

    g.region("Volume envelope")
    decay=g.select(age[6:14],[(g.either(enabled[0],enabled[1]),age[4:12]),
                   (g.either(enabled[2],enabled[6]),age[5:13]),(enabled[7],age[7:])])
    attack=g.label("attack",[g.inv(g.any(age[5:]))])[0]
    volume=g.label("volume",g.mux(attack,[0]*3+age[:5],[g.inv(w) for w in decay]))
    g.region("Signed multiplier")
    result=[0]*16
    for i,s in enumerate(volume):
        shifted=([0]*i+signed(wave,16))[:16]
        partial=[g.both(w,s) for w in shifted]
        result=g.add(result,partial,name="product" if i==7 else None)[0]
    g.region("Stereo balance")
    level=g.label("level",shr(result,3))
    soft=g.add(level,[g.inv(w) for w in shr(level,2)],1)[0]
    g.label("left",g.mux(g.either(enabled[2],enabled[5]),soft,level))
    g.label("right",g.mux(g.either(enabled[1],enabled[6]),soft,level))
    return g


def island():
    """One 10-bit symbol on each lane, for any PCM packet and character."""
    g=Fabric()
    samples=[(g.port("left"+s,16),g.port("right"+s,16)) for s in ("","_1")]
    pair=g.port("paired",1)[0]
    index=g.port("index",8)
    pos=g.port("character",5)
    sync=g.port("sync",2)

    def parity(wires):
        return g.reduce(g.xor,wires) if wires else 0

    def residue(body):
        # Each entry is the set of data bits feeding one parity output.
        # Cancel duplicate terms before building the XOR trees.
        bank=[set() for _ in range(8)]
        for i in range(len(body)):
            feedback=bank[0] ^ {i}
            bank=bank[1:]+[set()]
            for tap in (0,1,7):
                bank[tap]=bank[tap]^feedback
        return [parity([body[i] for i in sorted(term)]) for term in bank]

    def select_bit(bus):
        for pin in pos:
            bus=g.mux(pin,bus[1::2],bus[::2])
        return bus[0]

    g.region("Channel status")
    next_index=g.mux(g.is_value(index,191),[0]*8,g.add(index,[0]*8,1)[0])
    blocks=[]
    starts=[]
    for i,(l,r) in enumerate(samples):
        n=next_index if i else index
        common=g.any([g.is_value(n,k) for k in (2,25,33)])
        cl=g.either(common,g.is_value(n,20))
        cr=g.either(common,g.is_value(n,21))
        flags=[0,0,cl,parity(l+[cl]),0,0,cr,parity(r+[cr])]
        body=[0]*8+l+[0]*8+r+flags
        start=g.is_value(n,0)
        if i:
            body=[g.both(w,pair) for w in body]
            start=g.both(start,pair)
        else:
            g.label("status",flags)
        blocks.append(body)
        starts.append(start)
    header=g.label("header",bits(2,8)+[1,pair]+[0]*10+starts+[0,0])
    g.region("Packet check bits")
    head=header+g.label("header_check",residue(header))
    for i,name in enumerate(("sample_check","second_check")):
        blocks[i]=blocks[i]+g.label(name,residue(blocks[i]))
    g.region("Island interleave")
    # The sample packet always occupies the first slot in its island.
    blue=g.label("blue_nibble",sync+[select_bit(head),g.any(pos)])
    green=g.label("green_nibble",[select_bit(b[::2]) for b in blocks]+[0,0])
    red=g.label("red_nibble",[select_bit(b[1::2]) for b in blocks]+[0,0])
    g.region("TERC4 encoder")
    alphabet=(0x29c,0x263,0x2e4,0x2e2,0x171,0x11e,0x18e,0x13c,
              0x2cc,0x139,0x19c,0x2c6,0x28e,0x271,0x163,0x2c3)
    for name,pins in (("blue",blue),("green",green),("red",red)):
        codes=[bits(k,10) for k in alphabet]
        for selector in pins:
            codes=[g.mux(selector,one,zero) for zero,one in zip(codes[::2],codes[1::2])]
        g.label(name,codes[0])
    return g
