# This script runs inside nextpnr after the Gowin packer inserts BUFG.
# Match D863's board clock path. The alternate site also changes the
# HDMI clock lane to a different global spine.
buffers = [cell for name, cell in ctx.cells if cell.type == "BUFG"]
if len(buffers) != 1:
    raise RuntimeError("Expected one 27 MHz input buffer")
buffers[0].setAttr("BEL", "X0Y27/BUFG0")
# Either on-chip PLL can feed this divider, as in D863 and B550.
