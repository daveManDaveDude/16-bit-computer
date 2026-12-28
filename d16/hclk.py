"""Keep the parallel clock divider and all four serializers on one HCLK input.

This file runs on the host and in nextpnr's device context. The host also
checks the physical route *after* exporting the JSON used by gowin_pack.
"""
ROOT_PIN="X53Y45/F4"
COMMON="""
X28Y54/HCLK_IN2 X28Y54/HCLK_IN2/BRPLL0CLK0
X28Y54/HCLK1_SECT0_IN X28Y54/HCLK1_SECT0_IN/HCLK_IN2
X28Y54/HCLK1_SECT0_MUX2 X28Y54/HCLK1_SECT0_MUX2/HCLK1_SECT0_IN
X28Y54/CLKDIV_HCLK1_SECT0_HCLKIN X28Y54/CLKDIV_HCLK1_SECT0_HCLKIN/HCLK1_SECT0_MUX2
X1Y54/HCLK_OUT2 X28Y54/HCLK_OUT2/HCLK1_SECT0_MUX2
X23Y54/FCLKA X23Y54/FCLKA/HCLK_OUT2
X28Y54/HCLK1_SECT1_IN X28Y54/HCLK1_SECT1_IN/HCLK_IN2
X28Y54/HCLK1_SECT1_MUX2 X28Y54/HCLK1_SECT1_MUX2/HCLK1_SECT1_IN
X27Y54/HCLK_OUT3 X28Y54/HCLK_OUT3/HCLK1_SECT1_MUX2
X29Y54/FCLKA X29Y54/FCLKA/HCLK_OUT3
X33Y54/FCLKA X33Y54/FCLKA/HCLK_OUT3
X39Y54/FCLKA X39Y54/FCLKA/HCLK_OUT3
"""
TREE={ROOT_PIN:"",**dict(row.split() for row in COMMON.splitlines() if row)}
LANE_X=(29,33,39,23)


def check_device(ctx):
    root=ctx.getBelPinWire("X55Y45/PLL","CLKOUT")
    if root!=ROOT_PIN:
        raise RuntimeError("Unexpected PLL output")
    visited={root}
    for dest,pip in TREE.items():
        if pip:
            if ctx.getPipSrcWire(pip) not in visited or ctx.getPipDstWire(pip)!=dest:
                raise RuntimeError(f"Invalid direct connection {pip}")
            visited.add(dest)
    if ctx.getBelPinWire("X28Y54/CLKDIV_HCLK1_SECT0","HCLKIN") not in visited:
        raise RuntimeError("Unconnected HDMI divider")
    for x in LANE_X:
        if ctx.getBelPinWire(f"X{x}Y54/IOLOGICAO","FCLK") not in visited:
            raise RuntimeError(f"Unconnected HDMI serializer at {x}")
    print("Verified a single HCLK source up to the divider and four I/O blocks.")


def connect(module):
    from scripts.beacon_hdmi import verify_fast
    verify_fast(module)
    net=module["netnames"]["fast"]["attributes"]
    if set(net["ROUTING"].split(";")[2::3])!={"5"}:
        raise RuntimeError("Unexpected fast clock strength")
    for name,other in module["netnames"].items():
        if name!="fast":
            route=other["attributes"].get("ROUTING","")
            if TREE.keys() & set(route.split(";")[::3]):
                raise RuntimeError("Clock tree conflict with "+name)
    net["ROUTING"]=";".join(f"{w};{p};5" for w,p in TREE.items())
    for n,x in enumerate(LANE_X):
        cell=module["cells"][f"hdmi.lane[{n}].ser"]
        attrs=cell["attributes"]
        if attrs["IOLOGIC_FCLK"]!=("HCLK_OUT0" if n==3 else "HCLK_OUT1"):
            raise RuntimeError(f"Unexpected clock at lane {n}")
        attrs["IOLOGIC_FCLK"]="HCLK_OUT2" if n==3 else "HCLK_OUT3"


def verify(module):
    from scripts.beacon_hdmi import routes
    if routes(module["netnames"]["fast"]["attributes"]["ROUTING"])!=TREE:
        raise RuntimeError("Expected a single HCLK feed for D16")
    for n,x in enumerate(LANE_X):
        cell=module["cells"][f"hdmi.lane[{n}].ser"]
        attrs=cell["attributes"]
        if (attrs["IOLOGIC_FCLK"]!=("HCLK_OUT2" if n==3 else "HCLK_OUT3") or
            attrs["NEXTPNR_BEL"]!=f"X{x}Y54/IOLOGICAO" or
            cell["connections"]["FCLK"]!=module["netnames"]["fast"]["bits"]):
            raise RuntimeError(f"Wrong physical serializer clock at lane {n}")
    print("Verified all four D16 high-speed clocks and the divider.")


if "ctx" in globals():
    check_device(ctx)
