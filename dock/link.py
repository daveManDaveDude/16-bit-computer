"""Reserve the video PLL lock branch used on the TV-tested D16 cartridge."""
from pathlib import Path
import sys

if "ctx" in globals():
    sys.path.insert(0,str(Path.cwd()))
    from d16.audit import PLL, RESET_PATH
    from scripts.beacon_hdmi import RESET_PATHS, bind, check_device, connections
    check_device(ctx)
    bind(ctx, ctx.nets["hdmi.hold_tx[3]"], "X33Y37/DFF0", RESET_PATHS, STRENGTH_USER)
    for lane, bit, origin, path in connections():
        bind(ctx, ctx.nets[f"hdmi.lane[{lane}].bits[{bit}]"], origin, path, STRENGTH_USER)
    lock=ctx.nets["locked"]
    if lock.driver.cell.bel!=PLL or ctx.getBelPinWire(PLL,"LOCK")!=RESET_PATH[0]:
        raise RuntimeError("Unexpected PLL lock output")
    ctx.bindWire(RESET_PATH[0],lock,STRENGTH_USER)
    for pip in RESET_PATH[1:]:
        ctx.bindPip(pip,lock,STRENGTH_USER)
