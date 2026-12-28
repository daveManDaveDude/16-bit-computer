"""Verify Beacon's Glimmer software, G16 system, mount, SDRAM, UART and 720p scanout."""
import argparse
import struct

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


def verify_station():
    from .station import image,crc,MAGIC,SIZE,FILES,FILES_END,record
    from .volume import Document
    disc=image()
    for name,size in (("short",8),("full",SIZE//4)):
        payload=disc[:size*4]
        (BUILD/f"station-{name}.bin").write_bytes(payload+struct.pack(">II",MAGIC,crc(payload)))
        binary=f"build/station-{name}.vvp"
        run(["iverilog","-g2012","-s","station_tb",f"-Pstation_tb.WORDS={size}","-o",binary,
             "rtl/station.v","rtl/host.v","tests/nor.v","tests/station_tb.v"])
        result=run(["vvp",binary])
        if f"PASS {size} words" not in result or (size==8 and "power loss, rollback" not in result):
            raise AssertionError("Incomplete local flash disc simulation")
        if size==8:
            raw=bytes(FILES)+(BUILD/"station-banks.bin").read_bytes()
            if ("PASS eight slots" not in result or len(raw)!=FILES_END or record(raw,0)!=(1,0,5)):
                raise AssertionError("Missing simulated preferences or file banks")
            for slot in range(1,9):
                n=8159 if slot==8 else slot-1
                expected=Document(chr(64+slot)+".gl",("XY"*4096)[:n])
                version,side=(0,1) if slot==8 else (1,0)
                if record(raw,slot)!=(version,side,expected):
                    raise AssertionError(f"Failed to recover RTL save in slot {slot}")
            print("PASS recovered every document and preferences from RTL flash writes")


def verify(timed=False):
    run(["node","tests/beacon.js",*(["--timed"] if timed else [])])
    controls()
    bench("beacon_io","rtl/beacon_io.v")
    bench("host","rtl/host.v")
    verify_station()
    bench("sdram","rtl/memcheck.v","rtl/sdram.v","tests/sdr_chip.v")
    run(["node","tests/beacon_cpu.js"])
    bench("beacon_system","rtl/cpu.v","rtl/desktop.v","rtl/beacon_system.v")
    bench("desktop","rtl/video.v","rtl/desktop.v","rtl/sdram.v","rtl/underlay.v",
          "tests/sdr_chip.v",scenes=("desktop","large","lagoon","pointer"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timed",action="store_true",help="extend propagation checks through the editor")
    verify(parser.parse_args().timed)
