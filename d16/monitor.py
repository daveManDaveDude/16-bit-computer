"""Read the D16 HDMI diagnostics over the debug channel, independent of input."""
import argparse

from tools.board import connect
from tools.hdmi import check
from .board import AUDIO_PROFILES,DEFAULT_PROFILE,Console


class Monitor(Console):
    """Give tools.hdmi access to the same AV peripheral in the larger scan."""

    def ports(self):
        status=self.scan()
        if not status.healthy or not status.online or not status.running:
            raise OSError(f"D16 scanout stopped or a strip missed its deadline. {status}")
        return {"locked":True,"errors":status.rejected,"level":(status.meter>>8)&7,
                "samples":status.meter&255,"hdmi_audio":bool(status.meter&2048)}

    def video(self):
        s=self.scan()
        return f"frame {s.frames}, {s.picture:08x}, UART {s.accepted}/{s.rejected}"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial")
    p.add_argument("--silent",action="store_true",help="Require the six repeating signatures at a quiet start")
    p.add_argument("--seconds",type=float,default=1)
    p.add_argument("--mode",choices=[*AUDIO_PROFILES,"dvi"],
                   help=f"Change link mode until power off. Use {DEFAULT_PROFILE} to restore 720p with sound.")
    args=p.parse_args()
    if not .05<=args.seconds<=3600:
        p.error("Use a duration of 0.05 to 3600 seconds")
    request=None
    if args.mode:
        request=0 if args.mode=="dvi" else AUDIO_PROFILES[args.mode] | 128
    with connect(args.serial) as board:
        m=Monitor(board)
        m.ports()
        check(m,request,args.seconds,args.silent)


if __name__=="__main__":
    main()
