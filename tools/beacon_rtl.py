"""Verify Beacon's Glimmer software, G16 system, mount, SDRAM, UART and 720p scanout."""
import argparse

from . import desk
from .fpga import BUILD,run


def controls():
    r=desk.report_hd
    frames=[
        r(128,0,97,(1279,719)),r(0,0,192,(218,192)),r(0,0,0,(192,219)),
        b"\xc0x\xc0",b"\xc0\xdb\x22\xc0",desk.report(),
        r(32,0,219,(0,0)),r(128,4,65,(1279,719)),r(0,4,97,(0,0)),
        r(char=13),r(char=31),*(r(char=32+i) for i in range(65)),r(char=77)]
    path=BUILD/"hd-reports.bin"
    path.write_bytes(b"".join(bytes([len(f)])+f for f in frames))


def bench(name,*sources,scenes=("",)):
    top=name+"_tb"
    binary=f"build/{top}.vvp"
    run(["iverilog","-g2012","-s",top,"-o",binary,*sources,f"tests/{top}.v"])
    for scene in scenes:
        result=run(["vvp",binary,*(["+scene="+scene] if scene else [])])
        if "PASS " not in result:
            raise AssertionError(f"{top} did not reach the end of its checks")


def verify(timed=False):
    run(["node","tests/beacon.js",*(["--timed"] if timed else [])])
    controls()
    bench("beacon_io","rtl/beacon_io.v")
    bench("host","rtl/host.v")
    bench("sdram","rtl/memcheck.v","rtl/sdram.v","tests/sdr_chip.v")
    run(["node","tests/beacon_cpu.js"])
    bench("beacon_system","rtl/cpu.v","rtl/desktop.v","rtl/beacon_system.v")
    bench("desktop","rtl/video.v","rtl/desktop.v","rtl/sdram.v","rtl/underlay.v",
          "tests/sdr_chip.v",scenes=("desktop","large","lagoon","pointer"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timed",action="store_true",help="extend propagation checks through the editor")
    verify(parser.parse_args().timed)
