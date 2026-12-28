"""Beacon with a resident D16 cartridge. No host-side game or system service."""
from tools.fpga import BUILD

WORK = BUILD / "dock"
F4 = 30  # spare control code in the Beacon desktop keyboard protocol
