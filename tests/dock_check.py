"""Exercise the actual input window's event handlers without moving the PC mouse.

An in-memory receiver is the default. With --run the same test uses the
real UART and returns to Beacon. No hardware writes outside normal input.
"""
import argparse
import time
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch,call

from dock import board, controls
from tools.board import connect
from tools.tang import Link
from .test_beacon import unpack


class Receiver:
    def __init__(self,drop_first=False):
        self.drop_first=drop_first
        self.mode=controls.DESK
        self.keys=[]
        self.reports=[]

    def read(self):
        return bytes([self.mode])

    def write(self,p):
        if self.mode==controls.DESK:
            _,_,key,_=unpack(p)
            if key:self.keys.append(key)
            if key==controls.F4:self.mode=controls.GAME
        else:
            self.reports.append(p)
            if p==controls.RETURN:
                if self.drop_first:self.drop_first=False
                else:self.mode=controls.DESK


def test_pad(uart,exit_key="F12"):
    root=tk.Tk()
    root.withdraw()
    actions={}
    bridge=controls.Bridge(uart,controls.DESK)
    errors=[]
    def bind(widget,seq,fn,*args):
        actions[widget,seq]=fn

    def fail(*args,**kwargs):
        errors.append(args)
        root.quit()

    numlock=8 if root.tk.call("tk","windowingsystem")=="win32" else 16
    def key(name,state=0):
        event=SimpleNamespace(keysym=name,char="",state=state|numlock)
        result=actions[root,"<KeyPress>"](event)
        actions[root,"<KeyRelease>"](event)
        return result

    def start():
        pad=root.winfo_children()[0]
        assert key("F4") is None
        actions[pad,"<FocusIn>"](None)
        assert key("F4",0x20000) is None
        assert key("F11")=="break" and key("F11")=="break"
        assert attr.call_args_list==[call("-fullscreen",True),call("-fullscreen",False)]
        assert key("F4")=="break"
        root.after(80,entered)

    def entered():
        if bridge.mode!=controls.GAME:
            root.after(20,entered)
            return
        print("PASS focused pad received F11 and launched via F4 with Num Lock",flush=True)
        assert key("w")=="break"
        root.after(120,leave)

    def leave():
        assert bridge.mode==controls.GAME
        assert key(exit_key)=="break"
        root.after(200,finish)

    def finish():
        if bridge.mode!=controls.DESK:
            root.after(20,finish)
            return
        assert not bridge.game.held
        assert not bridge.desk.text
        print(f"PASS {exit_key} returned via the Tk event handler with Num Lock",flush=True)
        root.after_cancel(timeout)
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))

    root.report_callback_exception=fail
    with patch("tkinter.Tk",return_value=root),patch.object(tk.Misc,"bind",bind), \
            patch.object(root,"attributes") as attr,patch.object(tk.Canvas,"event_generate"), \
            patch.object(tk.Canvas,"winfo_pointerx",return_value=0), \
            patch.object(tk.Canvas,"winfo_pointery",return_value=0), \
            patch.object(tk.Canvas,"winfo_rootx",return_value=0), \
            patch.object(tk.Canvas,"winfo_rooty",return_value=0), \
            patch("tkinter.messagebox.showerror",side_effect=fail):
        root.after(20,start)
        timeout=root.after(12500,lambda:fail("Desktop hand-off timed out"))
        controls.window(bridge)
    if errors:
        e=errors[0]
        if len(e)==3 and isinstance(e[1],BaseException):
            raise e[1].with_traceback(e[2])
        raise AssertionError(errors)


def check(live=False,serial=None):
    if not live:
        uart=Receiver()
        test_pad(uart)
        assert uart.keys==[controls.F4]
        assert controls.report(1) in uart.reports and uart.reports.count(controls.RETURN)==1
        uart=Receiver(drop_first=True)
        test_pad(uart,"F8")
        assert uart.reports.count(controls.RETURN)==2
        print("PASS the input window recovered from a lost return report")
        return
    with Link("B",serial) as uart, connect(uart.serial) as b:
        board.safe_to_restart(b)
        assert controls.identify(uart,.5)==controls.DESK
        files=board.snapshot(b)
        editor=board.editor_copy(b)
        before=board.status(b)
        test_pad(uart)
        time.sleep(.1)
        board.safe_to_restart(b)
        assert board.snapshot(b)==files and board.editor_copy(b)==editor
        assert board.status(b).ticket==before.ticket
        print("PASS input-only Tang round trip with editor and files intact",board.field(b))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run",action="store_true",help="take control of an idle resident desktop on the Tang")
    ap.add_argument("--serial")
    args=ap.parse_args()
    check(args.run,args.serial)
