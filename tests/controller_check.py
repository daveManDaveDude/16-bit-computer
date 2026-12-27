"""Opt-in Tk and Windows audio test. No USB writes or audible output."""
import time
import tkinter as tk
from unittest.mock import patch
from tools import pad, pad_audio


class Bench:
    event=255
    fx=2
    def ports(self):
        return dict(port=0,event=self.event,effect=self.fx,errors=0,locked=True)

    def cpu(self):
        return dict(pc=0,ir=0,a=0,x=0,sp=0,rp=0)

    def video(self):
        return dict(picture=0,ticks=0,cost=0,count=0)

    def keys(self,mask):
        assert mask==0


def check():
    endpoints=pad_audio.devices()
    print(f"{len(endpoints)-1} Windows audio endpoints")
    created=[]
    played=[]
    class Silent(pad_audio.Output):
        def __init__(self,device):
            super().__init__(device,lambda _:bytes(19200))
            created.append(self)

        def play(self,effect):
            super().play(effect)
            played.append(effect)

    # Reuse all headers, retrigger immediately and wait for completion.
    out=Silent(-1)
    try:
        for i in range(1,9):
            out.play(i)
        out.play(1)
        limit=time.monotonic()+2
        while any(not h.flags&1 for _,h,_ in out.voices.values()):
            if time.monotonic()>limit:
                raise TimeoutError("Windows did not consume all silent buffers")
            time.sleep(.01)
    finally:
        out.close()
    assert not out.voices
    created.clear()
    played.clear()
    bench=Bench()
    root=tk.Tk()
    root.withdraw()
    errors=[]
    def error(*a,**kw):
        errors.append(a)
        root.quit()
    root.report_callback_exception=error
    def find(parent,label):
        for widget in parent.winfo_children():
            if isinstance(widget,tk.Button) and widget.cget("text")==label:
                return widget
            found=find(widget,label)
            if found is not None:
                return found
        return None
    def enable():
        find(root,"M   PC sound off").invoke()
        root.after(80,trigger)
    def trigger():
        assert not played
        bench.fx=1
        bench.event=0
        root.after(80,test)
    def test():
        assert played==[1]
        find(root,"Test").invoke()
        assert played==[1,5]
        find(root,"M   PC sound on").invoke()
        assert not created[-1].voices
        find(root,"M   PC sound off").invoke()
        root.after(80,stop)
    def stop():
        assert played==[1,5]
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))
    with patch("tkinter.Tk",return_value=root),patch("tkinter.messagebox.showerror",side_effect=error), \
            patch.object(pad_audio,"Output",Silent):
        root.after(50,enable)
        root.after(5000,lambda:error("Tk test timeout"))
        pad.window(bench)
    if errors:
        raise AssertionError(errors)
    assert len(created)==2 and all(not obj.voices for obj in created)
    print("PASS silent stereo buffers, overlap, header reuse, USB event wrap, mute and window close")


if __name__=="__main__":
    check()
