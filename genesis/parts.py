"""NAND circuits for clocked storage and the peripheral probes.

As in the CPU, inputs and buses are little endian. These circuits express
the digital functions at sample boundaries, independent of FPGA pipelining.
"""
from functools import lru_cache
from .nand import Fabric, read_bus, write_bus, propagate


def bits(number, width):
    return [(number >> i) & 1 for i in range(width)]


def below(g, a, b):
    """Unsigned less than, from the borrow of a minus b."""
    return g.inv(g.add(a, [g.inv(x) for x in b], 1)[1])


def register():
    g = Fabric()
    d = g.port("data",16)
    en = g.port("enable",1)[0]
    load = g.port("load",1)[0]
    transfer = g.port("transfer",1)[0]

    def bank(name, data, phase):
        g.region(name + " latch")
        gate = g.both(phase,en)
        q, nq, s, r = [], [], [], []
        for bit in data:
            s.append(g.nand(bit,gate))
            r.append(g.nand(g.inv(bit),gate))
            # Two cross-coupled NANDs. Forward reference to the complement.
            nxt = g.start + len(g.gates)
            q.append(g.nand(s[-1],nxt+1))
            nq.append(g.nand(r[-1],q[-1]))
            assert nq[-1] == nxt+1
        g.label(name+"_set_n",s)
        g.label(name+"_reset_n",r)
        g.label(name+"_bar",nq)
        return g.label(name,q)

    mid = bank("master",d,load)
    bank("q",mid,transfer)
    return g


def cell_trace(original, data, enable=True):
    """Start from a legal stored state. Delay every NAND, including feedback."""
    g = circuits()["cells"]
    values = bytearray(g.start+len(g.gates))
    values[1] = 1
    for port in ("master","q"):
        write_bus(values,g.names[port],original)
        write_bus(values,g.names[port+"_bar"],~original)
    write_bus(values,g.inputs["data"],original)
    settle(g,values)
    first, events = values[:], []
    for changes in (dict(data=data,enable=enable),dict(load=1),dict(load=0),
                    dict(transfer=1),dict(transfer=0)):
        target = values[:]
        for name, word in changes.items():
            write_bus(target,g.inputs[name],word)
        for step in propagate(g,values,target):
            events.append(step)
            for index, state in step.items():
                values[index] = state
    return first, events, values


def beam():
    g = Fabric()
    x,y = g.port("h",11),g.port("v",10)
    g.region("Pixel clock")
    end = g.is_value(x,1649)
    last = g.is_value(y,749)
    g.label("next_h",g.mux(end,[0]*11,g.add(x,[0]*11,1)[0]))
    g.label("next_v",g.mux(g.both(end,last),[0]*10,g.add(y,[0]*10,end)[0]))
    g.region("Sync generator")
    g.label("active",[g.both(below(g,x,bits(1280,11)),below(g,y,bits(720,10)))])
    for label, a, low, high in (("hsync",x,1390,1430),("vsync",y,725,730)):
        g.label(label,[g.both(g.inv(below(g,a,bits(low,len(a)))),below(g,a,bits(high,len(a))))])
    g.label("vblank",[g.both(g.is_value(x,0),g.is_value(y,720))])
    g.region("Fetch addresses")
    base = g.add([0]*8+y[2:],[0]*6+y[2:]+[0]*2,name="row_base")[0]
    g.add(base,x[2:]+[0]*7,name="sky_address")
    g.label("line_address",x[2:]+[y[2]])
    g.label("band",y[4:])
    return g


def palette():
    g = Fabric()
    mode = g.port("mode",2)
    pen = g.port("pen",8)
    bg, fg = g.port("backdrop",16),g.port("foreground",16)
    g.region("Raster palette")
    sky = g.label("sky",g.mux(mode[1],bg[11:]+bg[5:11]+bg[:5],bg))
    half = sky[1:]+[0]
    half[4] = half[10] = 0
    base = g.label("base",g.mux(mode[0],half,sky))
    g.region("Compositor")
    active = g.label("opaque",[g.any(pen)])[0]
    c = g.label("colour",g.mux(active,fg,base))
    g.label("red",c[13:]+c[11:])
    g.label("green",c[9:11]+c[5:11])
    g.label("blue",c[2:5]+c[:5])
    return g


def sprite():
    g = Fabric()
    pos = g.port("position",16)
    attr = g.port("attributes",16)
    x,y = g.port("column",9),g.port("row",8)
    texel = g.port("texel",4)
    rect,glyph,tile,ink = attr[15],pos[15],pos[9:],attr[8:12]
    g.region("Object bounds")
    large = g.both(attr[14],g.inv(rect))
    g.label("tile",tile)
    g.label("double",[large])
    side = g.mux(glyph,bits(8,8),bits(16,8))
    size = g.mux(large,[0]+side[:-1],side)
    width = g.label("width",g.mux(rect,g.add(tile+[0],[0]*8,1)[0],size))
    height = g.label("height",g.mux(rect,g.add(attr[12:15]+[0]*5,[0]*8,1)[0],size))
    dx = g.add(x,[g.inv(w) for w in pos[:9]],1,"dx")[0]
    dy = g.add(y,[g.inv(w) for w in attr[:8]],1,"dy")[0]
    inside = g.both(below(g,dx,width+[0]),below(g,dy,height))
    g.label("inside",[inside])
    g.region("Pattern address")
    def coordinate(d, mirror, label):
        src = g.mux(large,d[1:5],d[:4])
        return g.label(label,[g.xor(a,mirror) for a in src])
    u = coordinate(dx,attr[12],"u")
    v = coordinate(dy,attr[13],"v")
    g.label("pattern",g.mux(glyph,u[:3]+v[:3]+tile[:6]+[0,0,1],u+v+tile[:6]+[0]))
    g.cut = len(g.gates)
    g.region("Line writeback")
    pixel = g.label("pixel",g.mux(g.either(rect,glyph),ink+[0]*4,texel+ink))
    opaque = g.both(g.either(rect,g.any(texel)),g.any(pixel))
    g.label("write",[g.both(g.both(inside,opaque),below(g,x,bits(320,9)))])
    return g


def link():
    g = Fabric()
    data = g.port("byte",8)
    active = g.port("active",1)[0]
    sync = g.port("control",2)
    bias = g.port("bias",6)

    def count(wires,name):
        width = 1
        nums = [[p] for p in wires]
        while len(nums)>1:
            nums = [list(a)+[c] for a,c in (g.add(u,v) for u,v in zip(nums[::2],nums[1::2]))]
            width += 1
        return g.label(name,nums[0])

    g.region("Transition reduction")
    weight = count(data,"weight")
    invert = g.either(below(g,bits(4,4),weight),g.both(g.is_value(weight,4),g.inv(data[0])))
    prefix = [data[0]]
    for w in data[1:]:
        prefix.append(g.xor(prefix[-1],g.xor(w,invert)))
    tag = g.inv(invert)
    g.label("prefix",prefix+[tag])
    g.region("DC balance")
    balance = count(prefix,"ones")
    neutral = g.either(g.is_value(balance,4),g.is_value(bias,0))
    polarity = g.inv(g.xor(bias[-1],below(g,balance,bits(4,4))))
    flip = g.label("flip",g.mux(neutral,[invert],[polarity]))[0]
    payload = [g.xor(p,flip) for p in prefix]
    code = payload+[tag,flip]
    # Half disparity = previous + ones in emitted 10-bit symbol minus 5.
    pop = count(payload,"sent_ones")
    updated = g.add(bias,pop+[0,0],tag)[0]
    updated = g.add(updated,bits(-5,6),flip)[0]
    g.label("next_bias",g.mux(active,updated,[0]*6))
    g.region("Control periods")
    blank = g.select([0]*10,[(g.is_value(sync,i),bits(c,10))
                             for i,c in enumerate((0x354,0xab,0x154,0x2ab))])
    g.label("symbol",g.mux(active,code,blank))
    return g


def controls():
    g = Fabric()
    raw,prev,buttons = [g.port(name,2) for name in ("pins","sync","buttons")]
    timer = g.port("stable",16)
    ext = g.port("external",8)
    g.region("Button debounce")
    settled = g.inv(g.any([g.xor(x,y) for x,y in zip(raw,prev)]))
    ready = g.is_value(timer,65535)
    save = g.both(ready,settled)
    armed = g.label("next_buttons",g.mux(save,prev,buttons))
    g.label("next_stable",g.mux(settled,g.add(timer,[0]*16,g.inv(ready))[0],[0]*16))
    g.region("Controller mux")
    board = armed+[0]*4+[g.any(armed),0]
    g.label("keys",[g.either(b,e) for b,e in zip(board,ext)])
    return g


@lru_cache(maxsize=1)
def circuits():
    from .sound import voice, island
    return dict(cells=register(),beam=beam(),mixer=palette(),object=sprite(),
                link=link(),buttons=controls(),voice=voice(),island=island())


def settle(g,values):
    for i,(p,q) in enumerate(g.gates,g.start):
        values[i] = 1 ^ (values[p] & values[q])


def evaluate(name, **inputs):
    g = circuits()[name]
    values = bytearray(g.start+len(g.gates))
    values[1] = 1
    for port in g.inputs:
        write_bus(values,g.inputs[port],inputs[port])
    settle(g,values)
    return {key:read_bus(values,bus) for key,bus in g.names.items()}
