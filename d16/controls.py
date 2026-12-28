"""Focused keyboard and relative mouse for a D16 cartridge. No host engine."""
import argparse
from contextlib import suppress
import time

from tools.board import connect
from tools.tang import Link, usb_pair
from .board import Console, report

BINDINGS={"w":1,"up":1,"s":2,"down":2,"left":4,"right":8,"a":16,"d":32,
          "control_l":64,"control_r":64,"mouse1":64,"e":128,"space":128,"mouse3":128,
          "shift_l":256,"shift_r":256,"p":4096,"tab":8192,"backspace":32768,
          "r":32768,"return":128,"kp_enter":128}
COMMANDS={"f6":1,"f9":2,"f7":3,"f2":4,"escape":4}


class Pad:
    def __init__(self):
        self.held=set()
        self.taps=self.turn=self.warp=self.command=0

    def press(self,key):
        key=key.lower()
        if key in self.held:
            return
        self.held.add(key)
        if key in BINDINGS:
            self.taps|=BINDINGS[key]
        elif key in tuple("123456"):
            self.taps=(self.taps & ~3584)|(int(key)<<9)
        elif key in COMMANDS:
            self.command=COMMANDS[key]

    def release(self,key):
        self.held.discard(key.lower())

    def poll(self):
        mask=self.taps
        for key in self.held:
            mask|=BINDINGS.get(key,0)
        step=min(127,max(-127,self.turn))
        packet=report(mask,step,self.warp,self.command)
        self.taps=self.warp=self.command=0
        self.turn-=step
        return packet

    def clear(self):
        self.__init__()
        return report()


def window(uart):
    import tkinter as tk
    from tkinter import messagebox
    root=tk.Tk()
    root.title("D16  /  Tang keyboard and mouse")
    root.configure(bg="#101318")
    root.minsize(656,400)
    pad=Pad()
    canvas=tk.Canvas(root,bg="#101318",highlightthickness=0,width=788,height=488,takefocus=True)
    canvas.pack(fill="both",expand=True)
    full=focused=captured=closing=False
    timer=None
    last=time.monotonic()
    frames=0
    fps=None
    white="#fff6e4"
    grey="#b3bbbd"
    red="#ff6748"
    gold="#ffc366"

    def draw(event=None):
        w=canvas.winfo_width()
        h=canvas.winfo_height()
        if w<100:
            return
        canvas.delete("all")
        x=w//2
        y=h//2
        def text(px,py,value,size=11,colour=white,bold=False,align="center"):
            canvas.create_text(px,py,text=value,fill=colour,anchor=align,
                font=("Segoe UI",size,"bold" if bold else "normal"))
        canvas.create_rectangle(0,0,w,5,fill=red,width=0)
        canvas.create_rectangle(0,5,w,62,fill="#191d22",width=0)
        text(26,34,"D16",19,red,True,"w")
        text(94,35,"TANG NANO 20K    /    USB INPUT",10,grey,True,"w")
        status="Receiving video ticks" if fps is None else f"{fps:.0f} fps on Tang"
        text(w-26,35,status,11,gold,True,"e")
        text(x,y-101,"Look at HDMI 2" if captured else "Keyboard and mouse",22,white,True)
        text(x,y-63,("Mouse captured    /    Esc releases it" if captured else
             "Click here to capture the mouse, or press F11 for full screen.") if focused
             else "Click to focus this window. Controls are released.",12,grey)
        for j,(label,hint) in enumerate([
            ("W A S D","Move"),("Mouse   /   ← →","Turn"),("Shift","Run"),
            ("Left click   /   Ctrl","Fire"),("Right click   /   E","Use"),("1 – 6","Weapon")]):
            a=x+(j%3-1)*198
            b=y-14+(j//3)*72
            canvas.create_rectangle(a-94,b-18,a+94,b+44,fill="#1e232b",outline="#353942")
            text(a,b,label,11,gold,True)
            text(a,b+24,hint,10,white)
        text(x,h-41,"P   Menu      Tab   Map      R   Restart      F6   Save in RAM      F9   Load      F7   Sound",10,grey)
        text(x,h-19,("F11   Window" if full else "F11   Full screen")+"       F1   Mouse",9,red,True)

    def centre():
        return canvas.winfo_width()//2,canvas.winfo_height()//2

    def reposition():
        x,y=centre()
        canvas.event_generate("<Motion>",warp=True,x=x,y=y)

    def capture(value):
        nonlocal captured
        captured=value and focused
        canvas.configure(cursor="none" if captured else "arrow")
        if captured:
            reposition()
        draw()

    def focus(value):
        nonlocal focused
        if closing:
            return
        focused=value
        if not value:
            capture(False)
            with suppress(OSError):
                uart.write(pad.clear())
        draw()

    def toggle():
        nonlocal full
        full=not full
        root.attributes("-fullscreen",full)
        canvas.focus_set()
        root.after(80,lambda:capture(full))

    def press(e):
        if not focused:
            return
        if e.keysym=="Escape" and (full or captured):
            if full:
                toggle()
            capture(False)
        elif e.keysym=="F1":
            capture(not captured)
        elif e.keysym=="F11":
            toggle()
        elif not (e.state & 0x20000):
            pad.press(e.keysym)
        return "break"

    def button(e):
        canvas.focus_set()
        if captured:
            pad.press("mouse"+str(e.num))
        else:
            capture(True)

    def close():
        nonlocal closing
        if closing:
            return
        closing=True
        if timer is not None:
            root.after_cancel(timer)
        with suppress(OSError):
            uart.write(pad.clear())
        root.destroy()

    def tick():
        nonlocal timer,last,frames,fps
        timer=None
        if closing:
            return
        try:
            if captured and focused:
                x,y=centre()
                dx=root.winfo_pointerx()-canvas.winfo_rootx()-x
                dy=root.winfo_pointery()-canvas.winfo_rooty()-y
                if dx or dy:
                    pad.turn+=round(dx*.72)
                    reposition()
            if focused:
                uart.write(pad.poll())
            frames+=len(uart.read())
            now=time.monotonic()
            if now-last>=1:
                fps=frames/(now-last)
                frames=0
                last=now
                draw()
        except OSError as exc:
            focus(False)
            messagebox.showerror("D16 USB input",str(exc),parent=root)
            close()
            return
        timer=root.after(12,tick)

    canvas.bind("<Configure>",draw)
    canvas.bind("<FocusIn>",lambda e:focus(True))
    canvas.bind("<FocusOut>",lambda e:focus(False))
    canvas.bind("<ButtonPress>",button)
    canvas.bind("<ButtonRelease>",lambda e:pad.release("mouse"+str(e.num)))
    root.bind("<KeyPress>",press)
    root.bind("<KeyRelease>",lambda e:pad.release(e.keysym))
    root.protocol("WM_DELETE_WINDOW",close)
    canvas.focus_set()
    draw()
    tick()
    root.mainloop()


def attach(serial,*,test=False):
    with Link("B",serial) as uart:
        with connect(uart.serial) as board:
            d=Console(board)
            before=d.scan()
            if not before.online or not before.healthy:
                raise OSError("D16 isn't running. Use the Tang launcher first.")
            uart.write(report())
            after=d.wait(lambda s:s.accepted!=before.accepted,1)
            if after.rejected!=before.rejected:
                raise OSError("Tang rejected the control packet.")
            print("The Tang accepted keyboard and mouse input.",flush=True)
        if not test:
            window(uart)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial")
    p.add_argument("--test",action="store_true")
    a=p.parse_args()
    try:
        attach(usb_pair(a.serial),test=a.test)
    except (OSError,ValueError) as e:
        raise SystemExit(f"D16 input failed. {e}")


if __name__=="__main__":
    main()
