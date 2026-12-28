# This script runs inside nextpnr after the Gowin packer inserts BUFG.
# Match D863's board clock path. The alternate site also changes the
# HDMI clock lane to a different global spine.
buffers = [cell for name, cell in ctx.cells if cell.type == "BUFG"]
if len(buffers) != 1:
    raise RuntimeError("Expected one 27 MHz input buffer")
buffers[0].setAttr("BEL", "X0Y27/BUFG0")
# Select the same side of the HDMI clock network as B550.
plls = [cell for name, cell in ctx.cells if cell.type == "rPLL"]
if len(plls) != 1:
    raise RuntimeError("Expected one video PLL")
ctx.bindBel("X55Y45/PLL",plls[0],STRENGTH_USER)
