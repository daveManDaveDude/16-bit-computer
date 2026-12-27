"""Share a foreground PC keyboard and mouse with Beacon over the Tang's existing USB UART."""
import argparse
from collections import deque
from contextlib import contextmanager, suppress
import time

from .board import connect
from .tang import Link


def report(common=0, game=0, char=0, point=None):
    """One SLIP-framed state update. A nonzero character is a single typing event."""
    if not (0<=common<=255 and not common&64 and 0<=game<64):
        raise ValueError("Invalid input mask")
    if char not in (0,8,13) and not 32<=char<=95:
        raise ValueError("Invalid Orbit character")
    pixel=0
    if point is not None:
        x,y=point
        if not 0<=x<320 or not 0<=y<180:
            raise ValueError("Position outside Beacon")
        pixel=1+y*320+x
    elif common&128:
        raise ValueError("A click needs a position")
    data=bytes((0x47,common,game,char,pixel&255,pixel>>8))
    crc=0
    for value in data:
        crc^=value
        for _ in range(8):
            crc=((crc<<1)&255)^(7 if crc&128 else 0)
    framed=(data+bytes([crc])).replace(b"\xdb",b"\xdb\xdd").replace(b"\xc0",b"\xdb\xdc")
    return b"\xc0"+framed+b"\xc0"


@contextmanager
def serial_input(serial=None):
    """Confirm this is the intended receiver before sending pointer data.

    ER1 sees just the startup handshake. All user input travels on UART B.
    """
    with Link("B",serial) as uart:
        with connect(uart.serial) as board:
            old=board.inputs()
            uart.write(report())
            stop=time.monotonic()+.5
            while board.inputs()["accepted"]==old["accepted"]:
                if time.monotonic()>stop:
                    raise OSError("No input received. Close other serial tools and check the USB cable.")
                time.sleep(.005)
        try:
            yield uart
        finally:
            with suppress(OSError):
                uart.write(report())


COMMON={"left":1,"up":1,"right":2,"down":2,"escape":32,
        "mouse1":128,"mouse2":8,"mouse3":32}
PLAY={"a":1,"d":2,"space":4,"return":4,"kp_enter":4,"z":4,"x":8,
      "shift_l":8,"shift_r":8,"p":16}


class Inputs:
    """Hold short taps across at least one 60 Hz frame, including the click position."""
    def __init__(self, uart):
        self.uart=uart
        self.clear()

    def clear(self):
        self.held={}
        self.pending=0
        self.down_at={}
        self.text=deque()
        self.wheel=deque()
        self.point=self.click=None
        self.last=(0,None)
        self.sent=self.typed=self.wheeled=-1
        self.uart.write(report())

    def press(self, key, text=""):
        key=key.lower()
        if key=="mouse1" and self.point is None:
            return
        if key not in self.held:
            value=COMMON.get(key,0)|(PLAY.get(key,0)<<8)
            self.held[key]=value
            self.pending|=value
            if key=="mouse1":
                self.click=self.point
        char={"return":"\r","kp_enter":"\r","backspace":"\b"}.get(key,text.upper())
        if len(char)==1 and (char in "\r\b" or 32<=ord(char)<=95) and len(self.text)<128:
            self.text.append(ord(char))

    def release(self, key):
        self.held.pop(key.lower(),None)

    def scroll(self, delta):
        if delta and len(self.wheel)<12:
            self.wheel.append(1 if delta>0 else 2)

    def poll(self, now):
        held=0
        for v in self.held.values():
            held|=v
        if self.wheel and now-self.wheeled>=.060:
            self.pending|=self.wheel.popleft()
            self.wheeled=now
        mask=held|self.pending
        self.pending=0
        for bit in range(14):
            flag=1<<bit
            if mask&flag and not self.last[0]&flag:
                self.down_at[flag]=now
            if now-self.down_at.get(flag,-1)<.024:
                mask|=flag
        point=self.point
        if mask&128:
            if self.click and now-self.down_at[128]<.024:
                point=self.click
            elif point is None:
                point=self.last[1]
        char=0
        if self.text and now-self.typed>=.024:
            char=self.text.popleft()
            self.typed=now
        if char or self.last!=(mask,point) or now-self.sent>=.070:
            self.uart.write(report(mask&255,mask>>8,char,point))
            self.sent=now
            self.last=(mask,point)
        return self.last


def locate(x,y,width,height):
    """Map the 16:9 area, even when a PC monitor has a different shape."""
    w=min(width,height*16//9)
    h=min(height,width*9//16)
    x-=(width-w)//2
    y-=(height-h)//2
    if 0<=x<w and 0<=y<h:
        return x*320//w,y*180//h
    return None


def window(uart):
    import tkinter as tk
    from tkinter import messagebox
    tx=Inputs(uart)
    root=tk.Tk()
    root.title("Beacon  /  Keyboard and mouse")
    # Tk maps Num Lock to Mod1 on Windows. Keep it out of the shortcut
    # mask even when an extended key (e.g. a cursor key) is pressed.
    shortcuts=0x04 | 0x20000 | (0x10 if root.tk.call("tk","windowingsystem")=="win32" else 0x08)
    bg,base,faint,white,mint,amber="#0d131e","#111e30","#92abc6","#eef6ff","#64e6cd","#ffb265"
    root.configure(bg=bg)
    root.minsize(588,410)
    top=tk.Frame(root,bg=bg,padx=21,pady=15)
    top.pack(fill="x")
    def label(frame,text,size,colour,bold=False):
        return tk.Label(frame,text=text,bg=bg,fg=colour,
                        font=("Segoe UI",size,"bold" if bold else "normal"))
    label(top,"BEACON",15,amber,True).pack(side="left")
    label(top,"    Keyboard and mouse",12,white).pack(side="left")
    status=label(top,"",10,mint,True)
    status.pack(side="right")
    bottom=tk.Frame(root,bg=bg,padx=21,pady=13)
    bottom.pack(side="bottom",fill="x")
    label(bottom,"Esc  Desk      Wheel  Page      Hold left  Fly & fire",10,faint).pack(side="left")
    pad=tk.Canvas(root,width=704,height=396,highlightthickness=0,bg=bg,takefocus=True,cursor="crosshair")
    pad.pack(expand=True,fill="both",padx=22)
    fullscreen=focused=closed=False

    def draw(event=None):
        w,h=pad.winfo_width(),pad.winfo_height()
        sw,sh=min(w,h*16//9),min(h,w*9//16)
        x,y=(w-sw)//2,(h-sh)//2
        pad.delete("all")
        pad.create_rectangle(x,y,x+sw-1,y+sh-1,fill=base,outline="#2f485e")
        for j in range(1,9):
            for i in range(1,16):
                px,py=x+i*sw/16,y+j*sh/9
                if abs(px-w/2)>206 or abs(py-h/2)>43:
                    pad.create_line(px-1,py,px+1,py,fill="#2c4662",width=2)
        for i in (1,-1):
            for j in (1,-1):
                px,py=w/2+i*(sw/2-8),h/2+j*(sh/2-8)
                pad.create_line(px-i*14,py,px,py,px,py-j*14,fill=mint if focused else faint,width=2)
        pad.create_text(w//2,h//2-15,text="Move here, look at the TV" if focused else "Click to give Beacon control",
                        fill=white,font=("Segoe UI",16,"bold"))
        pad.create_text(w//2,h//2+16,text="Left click to select    ·    Right click for Beacon" if focused
                        else "Only this window forwards keys and mouse input.",fill=faint,font=("Segoe UI",11))
        pad.create_text(x+23,y+24,anchor="w",text="TANG NANO 20K   /   USB SERIAL",fill=faint,font=("Consolas",10))
        pad.create_text(x+sw-23,y+sh-24,anchor="e",text="F11   Window" if fullscreen else "320 × 180",
                        fill=faint,font=("Consolas",10))
        status.configure(text="●  Sending to Tang" if focused else "○  Input paused",fg=mint if focused else faint)

    def close():
        nonlocal closed
        if closed:
            return
        closed=True
        with suppress(OSError):
            tx.clear()
        root.destroy()

    def focus(value):
        nonlocal focused
        if focused==value or closed:
            return
        focused=value
        if not value:
            with suppress(OSError):
                tx.clear()
        draw()

    def toggle():
        nonlocal fullscreen
        fullscreen=not fullscreen
        root.attributes("-fullscreen",fullscreen)
        if fullscreen:
            top.pack_forget()
            bottom.pack_forget()
        else:
            top.pack(before=pad,fill="x")
            bottom.pack(before=pad,side="bottom",fill="x")
        pad.configure(takefocus=True)
        pad.pack_configure(padx=0 if fullscreen else 22)
        pad.focus_set()
        draw()

    def move(event):
        if focused:
            tx.point=locate(event.x,event.y,pad.winfo_width(),pad.winfo_height())

    def button(event):
        was=focused
        pad.focus_set()
        move(event)
        if was and tx.point is not None:
            tx.press("mouse"+str(event.num))

    def press(event):
        if not focused or event.state & shortcuts:
            return
        if event.keysym=="F11":
            toggle()
            return "break"
        tx.press(event.keysym,event.char)

    def tick():
        if closed:
            return
        if focused:
            try:
                mask,point=tx.poll(time.monotonic())
            except OSError as exc:
                focus(False)
                messagebox.showerror("Beacon USB input",str(exc),parent=root)
                close()
                return
            pad.delete("pointer")
            if point:
                x,y=point
                w,h=pad.winfo_width(),pad.winfo_height()
                sw,sh=min(w,h*16//9),min(h,w*9//16)
                px=(w-sw)//2+x*sw/320
                py=(h-sh)//2+y*sh/180
                pad.create_oval(px-9,py-9,px+9,py+9,outline=amber if mask&128 else mint,
                                width=2,tags="pointer")
        root.after(7,tick)

    tk.Button(bottom,text="F11   Full screen",command=toggle,takefocus=False,relief="flat",
              bg="#263549",fg=white,activebackground="#386053",activeforeground=white,
              font=("Segoe UI",10),cursor="hand2",padx=12,borderwidth=0).pack(side="right")
    pad.bind("<Configure>",draw)
    pad.bind("<Motion>",move)
    pad.bind("<Leave>",lambda e:setattr(tx,"point",None))
    pad.bind("<MouseWheel>",lambda e:focused and tx.scroll(e.delta))
    for i in range(1,4):
        pad.bind(f"<ButtonPress-{i}>",button)
        pad.bind(f"<ButtonRelease-{i}>",lambda e:tx.release("mouse"+str(e.num)))
    root.bind("<KeyPress>",press)
    root.bind("<KeyRelease>",lambda e:tx.release(e.keysym))
    # Toplevel bindings also see focus events for the canvas. A click or
    # fullscreen transition can move focus from the root to that child.
    root.bind("<FocusIn>",lambda e:focus(True))
    root.bind("<FocusOut>",lambda e:focus(False))
    root.protocol("WM_DELETE_WINDOW",close)
    pad.focus_set()
    root.after(0,tick)
    root.mainloop()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial",help="Tang USB debugger serial without A/B suffix")
    ap.add_argument("--check",action="store_true",help="test the UART with a neutral report and exit")
    args=ap.parse_args()
    try:
        with serial_input(args.serial) as uart:
            print("Connected to Beacon. Keyboard and mouse use USB UART B at 115200.")
            if not args.check:
                window(uart)
    except OSError as exc:
        raise SystemExit(f"{exc}\nClose FPGA Controller and serial tools first. Use the current SRAM or flash build.") from exc


if __name__=="__main__":
    main()
