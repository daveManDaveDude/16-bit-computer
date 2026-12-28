"""Exercise the real Tk bindings with a hidden window and an in-memory serial sink."""
from types import SimpleNamespace
import tkinter as tk
from unittest.mock import call,patch

from tools import desk
from .test_desk import Sink,decode
from .test_beacon import unpack


def check(hd=False,local=False):
    neutral=desk.report_hd() if hd else desk.report()
    root=tk.Tk()
    root.withdraw()
    sink=Sink()
    bindings={}
    errors=[]
    bind=tk.Misc.bind

    def watch(widget,sequence,callback,*args):
        bindings[widget,sequence]=callback
        # Test focus transitions explicitly, independent of desktop WM events.
        if sequence in ("<FocusIn>","<FocusOut>"):
            return
        return bind(widget,sequence,callback,*args)

    def fail(*args,**kwargs):
        errors.append(args)
        root.quit()

    def send(widget,kind,**params):
        return bindings[widget,"<"+kind+">"](SimpleNamespace(widget=widget,**params))

    def start():
        if local:
            assert root.title().endswith("Tang flash · Input only")
        pad=next(c for c in root.winfo_children() if isinstance(c,tk.Canvas))
        assert set(sink.sent)=={neutral},sink.sent
        send(root,"FocusOut")
        send(root,"KeyPress",keysym="k",char="k",state=0)
        send(root,"FocusIn")
        bindings[root,"<FocusOut>"](SimpleNamespace(widget=root))
        bindings[root,"<FocusIn>"](SimpleNamespace(widget=pad))
        numlock=8 if root.tk.call("tk","windowingsystem")=="win32" else 16
        send(root,"KeyPress",keysym="c",char="c",state=4)
        send(root,"KeyPress",keysym="d",char="d",state=0x20000)
        send(root,"KeyPress",keysym="a",char="a",state=numlock)
        send(root,"KeyPress",keysym="Right",char="",state=numlock|0x40000)
        if hd:
            send(root,"KeyPress",keysym="s",char="\x13",state=4|numlock)
            send(root,"KeyPress",keysym="F3",char="",state=1|numlock)
        with patch.object(pad,"winfo_width",return_value=640),patch.object(pad,"winfo_height",return_value=360):
            send(pad,"Configure")
            send(pad,"Motion",x=90,y=40)
            send(pad,"ButtonPress-1",num=1,x=320,y=180)
        root.after(240 if hd else 70,verify)

    def verify():
        events=[(unpack if hd else decode)(frame) for frame in sink.sent[1:]]
        if hd:
            assert (128,3,17,(640,360)) in events,events
            assert [ch for _,_,ch,_ in events if ch]==[17,97,2,19,156],events
        else:
            assert (130,1,65,28961) in events,events
            assert [ch for _,_,ch,_ in events if ch]==[65],events
        assert send(root,"KeyPress",keysym="F11",state=0)=="break"
        assert send(root,"KeyPress",keysym="F11",state=0)=="break"
        assert attr.call_args_list==[call("-fullscreen",True),call("-fullscreen",False)]
        send(root,"KeyPress",keysym="q",char="q",state=0)
        send(root,"FocusOut")
        assert sink.sent[-1]==neutral
        count=len(sink.sent)
        send(root,"KeyPress",keysym="e",char="e",state=0)
        root.after(120,lambda:resume(count))

    def resume(count):
        assert len(sink.sent)==count
        send(root,"FocusIn")
        root.after(100,lambda:finish(count))

    def finish(count):
        assert sink.sent[count:] and set(sink.sent[count:])=={neutral}
        root.after_cancel(timeout)
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))

    root.report_callback_exception=fail
    with patch("tkinter.Tk",return_value=root),patch.object(tk.Misc,"bind",watch), \
            patch.object(root,"attributes") as attr, \
            patch("tkinter.messagebox.showerror",side_effect=fail):
        root.after(40,start)
        timeout=root.after(5000,lambda:fail("Tk test timeout"))
        work=SimpleNamespace(error=None,disk=SimpleNamespace(folder=SimpleNamespace(name="Test"))) if hd and not local else None
        desk.window(sink,work,local=local)
    if errors:
        if len(errors[0])==3 and isinstance(errors[0][1],BaseException):
            raise errors[0][1].with_traceback(errors[0][2])
        raise AssertionError(errors)
    assert sink.sent[-1]==neutral
    print("PASS","Standalone Beacon" if local else "Beacon 2" if hd else "Beacon 1.1",
          "Tk pointer, click, text, hotkeys, fullscreen, focus loss, queue release and close")


if __name__=="__main__":
    check()
    check(True)
    check(True,local=True)
