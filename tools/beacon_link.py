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
    args=parser.parse_args()
    check_media()
    for name in ("effects","beacon_link"):
        subprocess.run(["node","tests/"+name+".js"],cwd=ROOT,check=True)
    script()
    modules="cpu video phy display effects av serial beacon_io host sdram memcheck desktop underlay beacon_system beacon"
    receiver=compile_model(args.wsl,"beacon_scanout","build/beacon-link","beacon_link.cpp",[
        "-DGENESIS_AUDIO","-DBEACON",*("rtl/"+name+".v" for name in modules.split()),
        "tests/sdr_chip.v","tests/beacon_scanout.v"])
    subprocess.run(receiver,cwd=ROOT,check=True)


if __name__=="__main__":
    main()
