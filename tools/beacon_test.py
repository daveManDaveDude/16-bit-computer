"""Opt-in Tang Nano 20K integration tests. Temporary SRAM and disposable documents only."""
import argparse
from contextlib import contextmanager, ExitStack
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from genesis.glimmer import compile_file
from .beacon import DEFAULT, Desktop, check_uart, control
from .board import connect
from .desk import report_hd
from .desktop import check_media
from .fpga import BUILD,ROOT
from .hdmi import GAME_MODE, check as check_hdmi, snapshot
from .pack import check_board
from .tang import Link
from .volume import Volume


class Bench:
    def __init__(self,board,uart,disk):
        self.board=board
        self.uart=uart
        self.disk=disk
        self.symbols=json.loads((BUILD/"beacon-os.json").read_text(encoding="ascii"))["symbols"]
        self.host=Desktop(board)
        self.host.mount(disk)
        check_uart(board,uart)
        self.until(lambda:self.val("mounted") and self.val("connected") and self.val("current")==1)
        self.wait(.15)
        self.check()

    def val(self,key):
        return self.board.read(self.symbols[key][0])

    def check(self,**expected):
        status=self.board.ports()
        if status["errors"] or not status["locked"] or not status["hdmi_audio"]:
            raise AssertionError(status)
        if self.board.ask(0x5004)[3]:
            raise AssertionError("UART rejected a report")
        for key,value in expected.items():
            actual=self.val(key)
            if actual!=value:
                raise AssertionError(f"{key} was {actual}, expected {value}")

    def wait(self,seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            self.host.service(time.monotonic())
            time.sleep(.005)

    def until(self,test,seconds=8):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            self.wait(.025)
            state=self.host.exchange()
            if state.ready and test():
                return
        raise TimeoutError(f"mode {state.mode}, flags {state.flags:04x}, "
                           f"USB {self.board.ask(0x5004)}, CPU {self.board.cpu()}")

    def os(self):
        return self.host.exchange().mode==0

    def send(self,buttons=0,game=0,char=0,point=None,delay=.064):
        self.uart.write(report_hd(buttons,game,char,point))
        self.wait(delay)

    def key(self,c):
        self.send(char=c)

    def click(self,x,y):
        self.send(buttons=128,point=(x,y))
        self.send(point=(x,y))

    def typein(self,s):
        for ch in s:
            self.send(char=13 if ch=="\n" else ord(ch),delay=.026)
        self.wait(.105)

    def expect_mode(self,mode):
        self.until(lambda:self.host.exchange().mode==mode)
        self.wait(.15)
        self.check()

    def build(self,run=False,timeout=10):
        self.key(12 if run else 18)
        self.until(lambda:self.os() and self.val("built") and not self.val("task") and
                   (not run or self.val("worked") or self.val("diagnostic")),timeout)
        self.wait(.12)

    def compare(self,path):
        seed=compile_file(path)
        report=self.host.read(0x270000,6)
        n=len(seed.image.words)
        if report[:3]!=[n,seed.used,0]:
            raise AssertionError(f"Forge report {report}, expected {n}, {seed.used}, 0")
        words=self.host.read(0x280000,n)
        for i,(word,reference) in enumerate(zip(words,seed.image.words,strict=True)):
            if word!=reference:
                raise AssertionError(f"Word {i}: {word:04x} vs {reference:04x}")
        print(f"PASS {path.name} compiled on Tang, {n:,} words read back, {report[5]:,} tokens",flush=True)

    def picture(self):
        # Fixed clock and an idle pointer for comparison with tests/beacon.js.
        self.uart.write(report_hd())
        self.host.exchange(0xb201,17*256+28)
        time.sleep(.20)
        v=self.board.video()
        return f"{v['commands']:04x}{v['picture']:04x}"

    def desktop(self):
        self.check(front=2,length=len(self.disk.documents[0].body),changed=0)
        # Check all six rolling schedules on a quiet desktop. This probe
        # stops before the high-speed serializers and the HDMI cable.
        check_hdmi(self.board,seconds=.70,silent=True)
        self.wait(.1)
        normal=self.picture()
        self.key(25)
        large=self.picture()
        self.check(magnify=1)
        self.click(924,117)
        double=self.picture()
        self.check(visible_rows=15,visible_cols=59,zoomed=1)
        observed={"normal":normal,"large":large,"double":double}
        reference=json.loads((BUILD/"beacon-signatures.json").read_text(encoding="ascii"))
        if observed!=reference:
            raise AssertionError(f"HDMI signatures {observed} differ from ISA {reference}")
        print("PASS desktop RGB matches the three ISA signatures",observed,flush=True)
        self.key(16)
        self.key(24)
        self.wait(.25)
        self.check(changed=1,length=0)
        self.key(26)
        self.wait(.25)
        self.check(length=len(self.disk.documents[0].body),changed=0)
        self.click(1255,26)
        self.key(25)
        self.click(120,175)
        self.check(current=2,front=2,changed=0)
        self.key(10)
        self.typein("OUT")
        self.key(13)
        self.wait(.14)
        self.check(row=2,changed=0,modal=0)
        if self.val("caret")-self.val("anchor")!=3:
            raise AssertionError("Missing search result")
        self.key(29)
        self.typein("1")
        self.key(13)
        self.check(row=0,caret=0,changed=0)
        self.click(730,677)
        self.key(1)
        self.typein("FfFf")
        self.key(13)
        self.check(front=5,bank=63,address=65528,watch_address=65535,highlight=1)
        self.key(27)
        self.check(front=2)
        print("PASS find, go to line and RAM monitor at the last word",flush=True)
        self.build(True)
        self.check(diagnostic=0,worked=1,result=2026,have_result=1,front=3)
        self.compare(ROOT/"examples/Sum.gl")
        self.key(14)
        program="proc main()\n  out(41*50+5)\nend\n"
        self.typein(program)
        self.check(length=len(program),changed=1)
        self.key(19)
        self.check(modal=2)
        self.typein("Chip.gl")
        self.key(13)
        self.until(lambda:self.val("modal")==0)
        self.check(current=5,changed=0)
        path=self.disk.folder/"Chip.gl"
        if path.read_bytes()!=program.encode("ascii"):
            raise AssertionError("Save readback differs from editor text")
        self.click(140,140)
        self.check(current=1)
        self.click(140,295)
        self.check(current=5,length=len(program))
        self.build(True)
        self.check(result=2055,diagnostic=0,worked=1)
        self.compare(path)
        self.host.mount(Volume(self.disk.folder))
        self.key(14)
        self.typein("proc main()\n  out(missing)\nend\n")
        self.build()
        self.check(front=3,diagnostic=13,bad_line=2)
        print("PASS physical save, reopen, reconnect, diagnostic",flush=True)
        self.click(211,675)
        self.key(16)
        self.typein("proc main()\n  out(0x7e0f)\n  out(65535)\n  out(4321)\n"
                    "  out(0x7e0f)\n  out(65535)\n  out(input()+input())\nend\n")
        self.build(True)
        self.check(result=4321,diagnostic=0)
        if self.host.read(4194303,1)!=[4321]:
            raise AssertionError("Last guest RAM address failed")
        self.click(211,675)
        self.key(16)
        self.typein("proc main()\n  while 1\n  end\nend\n")
        self.key(12)
        self.expect_mode(2)
        self.key(31)
        self.expect_mode(0)
        self.check(interrupted=1,front=2,changed=1)
        self.click(140,140)
        self.check(modal=1)
        self.click(497,403)
        self.check(current=1)
        self.key(12)
        self.expect_mode(2)
        if self.board.video()["count"]!=1:
            raise AssertionError("Flight has no sprite")
        self.key(31)
        self.expect_mode(0)
        self.check(interrupted=1,current=1)
        print("PASS private heap, stop without SHOW, launch Flight, return",flush=True)
        self.click(598,678)
        self.click(725,225)
        self.until(lambda:Volume(self.disk.folder).settings==1,3)
        self.check(settings=1,front=4)
        self.click(817,369)
        if self.board.ports()["effect"]!=7:
            raise AssertionError("Missing test sound")
        self.click(590,455)
        self.until(lambda:Volume(self.disk.folder).settings==0,3)
        self.check(settings=0)
        self.key(27)
        self.click(460,672)
        self.expect_mode(3)
        self.send(game=4,delay=.2)
        self.send()
        if self.board.ports()["effect"]!=5 or not self.board.video()["count"]:
            raise AssertionError("Cartridge did not launch")
        self.key(31)
        self.expect_mode(0)
        self.check(current=1)
        if snapshot(self.board)[0]!=GAME_MODE:
            raise AssertionError("Wrong HDMI mode after return")
        print("PASS control panel, Sundiver, sound events and HDMI mode",flush=True)
        print(f"{self.board.ask(0x5004)[4]} UART reports, no rejects",flush=True)


def exercise(serial=None,self_host=False,run_desktop=True,*,restore=None):
    """Preflight all files before taking ownership of the running Tang."""
    check_board("-beacon")
    check_media()
    if run_desktop:
        subprocess.run(["node","tests/beacon.js","--screens"],cwd=ROOT,check=True)
    if restore is not None:
        Volume(restore)
    with TemporaryDirectory(dir=BUILD,prefix="beacon-test-") as session, ExitStack() as cleanup:
        folder=Path(session)
        play=Volume(folder/"Play") if run_desktop else None
        armed=False

        @contextmanager
        def start(disk):
            nonlocal armed
            with connect(serial,BUILD/"beacon.fs") as b:
                # Only restart the user's desktop if we actually loaded a test image.
                # The connection must close first, even on a UART or assertion failure.
                if restore is not None and not armed:
                    cleanup.callback(control,serial,restore,load=True,mount=True)
                    armed=True
                with Link("B",b.tap.link.serial) as uart:
                    yield Bench(b,uart,disk)

        if self_host:
            source=ROOT/"desktop"
            for name in ("main","apps","compiler","editing","editor","shell","system","volume"):
                path=source/(name+".gl")
                (folder/path.name).write_bytes(path.read_bytes())
            disk=Volume(folder)
            disk.documents.sort(key=lambda d:(d.name!="main.gl",d.name))
            with start(disk) as t:
                t.build(timeout=40)
                t.compare(source/"main.gl")
        if run_desktop:
            with start(play) as t:
                t.desktop()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sram",action="store_true",required=True,
                        help="replace the current volatile FPGA session, discarding unsaved work")
    parser.add_argument("--serial")
    parser.add_argument("--folder",default=DEFAULT,help="mount after testing")
    parser.add_argument("--self-host",action="store_true",help="also rebuild Beacon on the Tang")
    args=parser.parse_args()
    exercise(args.serial,args.self_host,restore=args.folder)
    print("PASS. Left Beacon on HDMI with your regular folder. Flash unchanged.")


if __name__=="__main__":
    main()
