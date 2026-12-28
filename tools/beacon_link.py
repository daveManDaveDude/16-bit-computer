"""Run the Beacon board through SDRAM pins, UART and an independent HDMI receiver."""
import argparse
import subprocess

from .desk import report_hd
from .desktop import check_media
from .fpga import BUILD,ROOT
from .scanout import compile_model


def script():
    def click(x,y):
        return report_hd(128,point=(x,y)),report_hd()

    def key(c):
        return (report_hd(char=c),)

    # Wait for an exact, fully decoded 720p scan before advancing.
    plan=[("desktop",()),("large",key(25)),("desktop",key(25)),
          ("sum",click(120,175)),("result",key(12)),("source",click(120,140)),
          ("flight",key(12)),("flight2",()),("return",key(31)),
          ("sundiver",click(460,672)),("resume",key(31)),
          ("control",click(598,678)),("chime",click(817,369))]
    (BUILD/"link-plan.txt").write_text("".join(
        f"{name} {len(frames)} {b''.join(frames).hex() or '-'}\n" for name,frames in plan),
        encoding="ascii",newline="\n")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wsl",metavar="DISTRO",help="Linux distribution with make, g++ and Python 3")
    parser.add_argument("--station",action="store_true",help="boot through SPI pins without any PC disc traffic")
    args=parser.parse_args()
    check_media()
    for name in ("effects","beacon_link"):
        extra=["--station"] if name=="beacon_link" and args.station else []
        subprocess.run(["node","tests/"+name+".js",*extra],cwd=ROOT,check=True)
    script()
    modules="cpu video phy display effects av serial beacon_io host sdram memcheck desktop underlay beacon_system beacon"
    flags=[]
    if args.station:
        from .station import image
        (BUILD/"link-station.bin").write_bytes(image())
        modules+=" station"
        flags=["-DSTATION","-CFLAGS","-DSTATION"]
    directory="build/station-link" if args.station else "build/beacon-link"
    receiver=compile_model(args.wsl,"beacon_scanout",directory,"beacon_link.cpp",[
        "-DGENESIS_AUDIO","-DBEACON",*flags,*("rtl/"+name+".v" for name in modules.split()),
        "tests/sdr_chip.v","tests/beacon_scanout.v"])
    subprocess.run(receiver,cwd=ROOT,check=True)


if __name__=="__main__":
    main()
