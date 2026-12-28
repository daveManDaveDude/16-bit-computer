"""Share a foreground PC keyboard and mouse with Beacon over the Tang's existing USB UART."""
import argparse
from collections import deque
from contextlib import contextmanager, suppress
import time

from .board import connect
from .tang import Link, usb_uart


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
    return encode(data)


def report_hd(common=0,game=0,char=0,point=None):
    """Absolute 11+10-bit pointer, raw ASCII or one editing key and Shift."""
    if not (0<=common<=255 and not common&64 and 0<=game<64 and 0<=char<256):
        raise ValueError("Invalid desktop event")
    if point is None:
        if common&128:
            raise ValueError("A click needs a position")
        x,y=2047,1023
    else:
        x,y=point
        if not 0<=x<1280 or not 0<=y<720:
            raise ValueError("Outside the desktop")
    return encode(bytes((0x60|(y>>5),common,game,char,x&255,((y&31)<<3)|(x>>8))))


def encode(data):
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
EDIT={"left":1,"right":2,"up":3,"down":4,"prior":5,"next":6,"home":7,
      "backspace":8,"tab":9,"end":11,"f5":12,"return":13,"kp_enter":13,
      "f6":18,"f1":20,"f2":25,"f3":28,"escape":27,"f8":31,"f12":31,"delete":127}
CTRL={"f":10,"g":29,"n":14,"o":15,"a":16,"c":17,"s":19,"y":21,"v":22,"w":23,"x":24,"z":26}


class Inputs:
    """Hold short taps across at least one 60 Hz frame, including the click position."""
    def __init__(self, uart,hd=False):
        self.uart=uart
        self.hd=hd
        self.report=report_hd if hd else report
        self.clear()

    def clear(self):
        self.held={}
        self.pending=0
        self.down_at={}
        self.text=deque()
        self.wheel=deque()
        self.edges=deque()
        self.button_at=-1
        self.point=self.click=None
        self.last=(0,None)
        self.sent=self.typed=self.wheeled=-1
        self.uart.write(self.report())

    def pointer_edge(self):
        if len(self.edges)<8:
            buttons=0
            for flags in self.held.values():
                buttons|=flags&0xa8
            self.edges.append((buttons,self.point or (self.click if buttons&128 else None)))

    def press(self, key, text="",ctrl=False,shift=False):
        key=key.lower()
        if key=="mouse1" and self.point is None:
            return
        if key in self.held and self.hd and (key in ("f1","f2","f5","f6","f8","f12") or
                                           (ctrl and key not in ("z","y"))):
            return
        if key not in self.held:
            common=COMMON.get(key,0)
            game=PLAY.get(key,0)
            if self.hd and not key.startswith("mouse"):
                game=(game|common) if not ctrl else 0
                common=0
            value=common|(game<<8)
            self.held[key]=value
            if key=="mouse1":
                self.click=self.point
            if self.hd and key.startswith("mouse"):
                self.pointer_edge()
            else:
                self.pending|=value
        if self.hd:
            code=CTRL.get(key,0) if ctrl else EDIT.get(key,0)
            if ctrl and shift and key=="z":
                code=21
            if not ctrl and not code and len(text)==1 and 32<=ord(text)<=126:
                code=ord(text)
            if code==31:
                self.text.clear()
            if code and len(self.text)<128:
                self.text.append(code|(128 if shift else 0))
            return
        char={"return":"\r","kp_enter":"\r","backspace":"\b"}.get(key,text.upper())
        if len(char)==1 and (char in "\r\b" or 32<=ord(char)<=95) and len(self.text)<128:
            self.text.append(ord(char))

    def release(self, key):
        k=key.lower()
        if self.held.pop(k,None) is not None and self.hd and k.startswith("mouse"):
            self.pointer_edge()

    def scroll(self, delta):
        if delta and len(self.wheel)<12:
            self.wheel.append(1 if delta>0 else 2)

    def poll(self, now):
        held=0
        for v in self.held.values():
            held|=v
        if not self.edges and self.wheel and now-self.wheeled>=.060:
            self.pending|=self.wheel.popleft()
            self.wheeled=now
        mask=held|self.pending
        self.pending=0
        for bit in range(14):
            flag=1<<bit
            if self.hd and flag&0xa8:
                continue
            if mask&flag and not self.last[0]&flag:
                self.down_at[flag]=now
            if now-self.down_at.get(flag,-1)<.024:
                mask|=flag
        point=self.point
        if self.hd:
            # Long paints and very short taps must retain both screen
            # positions. Guest games sample buttons only once per SHOW.
            if self.edges and now-self.button_at>=.024:
                buttons,point=self.edges.popleft()
                mask=(mask&~0xa8)|buttons
                self.button_at=now
            elif now-self.button_at<.024:
                mask=(mask&~0xa8)|(self.last[0]&0xa8)
                point=self.last[1]
        elif mask&128 and self.click and now-self.down_at[128]<.024:
            point=self.click
        if mask&128 and point is None:
            point=self.last[1] or self.click
        char=0
        if self.text and now-self.typed>=.024:
            char=self.text.popleft()
            self.typed=now
        if char or self.last!=(mask,point) or now-self.sent>=.070:
            self.uart.write(self.report(mask&255,mask>>8,char,point))
            self.sent=now
            self.last=(mask,point)
        return self.last


def locate(x,y,width,height,hd=False):
    """Map the 16:9 area, even when a PC monitor has a different shape."""
    w=min(width,height*16//9)
    h=min(height,width*9//16)
    x-=(width-w)//2
    y-=(height-h)//2
    if 0<=x<w and 0<=y<h:
        return (x*1280//w,y*720//h) if hd else (x*320//w,y*180//h)
    return None


def shortcut_mask(system):
    """Tk on Windows reports Num Lock as Mod1 (8), including on F-keys."""
    return 0x20000 | (0x10 if system=="win32" else 0x08)


def window(uart,work=None,*,local=False):
    import tkinter as tk
    from tkinter import messagebox
    hd=local or work is not None
    tx=Inputs(uart,hd)
    root=tk.Tk()
    title="Beacon  /  Keyboard and mouse"
    if local:
        title+="  /  Tang flash · Input only"
    elif hd:
        title+="  /  "+work.disk.folder.name
    root.title(title)
    shortcuts=0x04 | shortcut_mask(root.tk.call("tk","windowingsystem"))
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
    hints="F1  Help    F5  Run    F6  Build    F12  Return" if hd else "Esc  Desk      Wheel  Page      Hold left  Fly & fire"
    label(bottom,hints,10,faint).pack(side="left")
    pad=tk.Canvas(root,width=704,height=396,highlightthickness=0,bg=bg,takefocus=True,cursor="crosshair")
    pad.pack(expand=True,fill="both",padx=22)
    fullscreen=focused=closed=False
    timer=None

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
        hint="Drag a title to move    ·    Right click for apps" if hd else "Left click to select    ·    Right click for Beacon"
        pad.create_text(w//2,h//2+16,text=hint if focused
                        else "Only this window forwards keys and mouse input.",fill=faint,font=("Segoe UI",11))
        pad.create_text(x+23,y+24,anchor="w",text="TANG NANO 20K   /   USB SERIAL",fill=faint,font=("Consolas",10))
        pad.create_text(x+sw-23,y+sh-24,anchor="e",text="F11   Window" if fullscreen else ("1280 × 720" if hd else "320 × 180"),
                        fill=faint,font=("Consolas",10))
        status.configure(text="●  Sending to Tang" if focused else "○  Input paused",fg=mint if focused else faint)

    def close():
        nonlocal closed
        if closed:
            return
        closed=True
        if timer is not None:
            root.after_cancel(timer)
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
            tx.point=locate(event.x,event.y,pad.winfo_width(),pad.winfo_height(),hd)

    def button(event):
        was=focused
        pad.focus_set()
        move(event)
        if was and tx.point is not None:
            tx.press("mouse"+str(event.num))

    def release_button(event):
        move(event)
        tx.release("mouse"+str(event.num))

    def press(event):
        if not focused or event.state & (shortcuts & ~4 if hd else shortcuts):
            return
        if event.keysym=="F11":
            toggle()
            return "break"
        tx.press(event.keysym,event.char,bool(event.state&4),bool(event.state&1))
        if hd:
            return "break"

    def tick():
        nonlocal timer
        timer=None
        if closed:
            return
        if work and work.error:
            messagebox.showerror("Beacon disc",str(work.error),parent=root)
            close()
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
                px=(w-sw)//2+x*sw/(1280 if hd else 320)
                py=(h-sh)//2+y*sh/(720 if hd else 180)
                pad.create_oval(px-9,py-9,px+9,py+9,outline=amber if mask&128 else mint,
                                width=2,tags="pointer")
        timer=root.after(7,tick)

    tk.Button(bottom,text="F11   Full screen",command=toggle,takefocus=False,relief="flat",
              bg="#263549",fg=white,activebackground="#386053",activeforeground=white,
              font=("Segoe UI",10),cursor="hand2",padx=12,borderwidth=0).pack(side="right")
    pad.bind("<Configure>",draw)
    pad.bind("<Motion>",move)
    pad.bind("<Leave>",lambda e:setattr(tx,"point",None))
    pad.bind("<MouseWheel>",lambda e:focused and tx.scroll(e.delta))
    for i in range(1,4):
        pad.bind(f"<ButtonPress-{i}>",button)
        pad.bind(f"<ButtonRelease-{i}>",release_button)
    root.bind("<KeyPress>",press)
    root.bind("<KeyRelease>",lambda e:tx.release(e.keysym))
    # Toplevel bindings also see focus events for the canvas. A click or
    # fullscreen transition can move focus from the root to that child.
    root.bind("<FocusIn>",lambda e:focus(True))
    root.bind("<FocusOut>",lambda e:focus(False))
    root.protocol("WM_DELETE_WINDOW",close)
    pad.focus_set()
    timer=root.after(0,tick)
    root.mainloop()


def local_input(serial,check=False):
    """Verify the local disc and UART once. Release JTAG before handling input."""
    from .beacon import Desktop,check_uart
    with Link("B",serial) as uart:
        with connect(serial) as board:
            state=Desktop(board).check()
            if not state.mounted:
                reason={60:"Unexpected flash ID",61:"System disc missing or damaged",
                        62:"Could not read saved files"}.get(state.job>>10,"Disc not ready")
                raise OSError(f"{reason}. The USB desktop is available via Beacon Desktop.cmd.")
            check_uart(board,uart,0x4703)
        print("Beacon is running from Tang flash. USB input only. Saves stay on the Tang.",flush=True)
        if not check:
            try:
                window(uart,local=True)
            finally:
                with suppress(OSError):
                    uart.write(report_hd())


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial",help="Tang USB debugger serial without A/B suffix")
    ap.add_argument("--folder",help="folder to mount at startup or reconnect to the running desktop")
    ap.add_argument("--check",action="store_true",help="test the UART with a neutral report and exit")
    args=ap.parse_args()
    try:
        serial=usb_uart(args.serial)
        # The resident machine announces its input mode at 60 Hz. Listen
        # to UART B first so an ordinary session never even opens JTAG.
        from dock.controls import attach as resident
        if resident(serial,check=args.check,folder=args.folder):
            return
        with connect(serial,wait_startup=True) as board:
            version=board.ask(0x5004)[5:]
        if version==[0x4704,0x534c]:
            resident(serial,check=args.check,folder=args.folder,required=True)
            return
        if version[-1]==0xd016:
            # The wider cartridge scan keeps the 128-bit Genesis prefix.
            # attach checks the complete signature before sending any input.
            if args.folder:
                raise OSError("D16 uses controls only. Reconnect without a folder.")
            from d16.controls import attach
            attach(serial,test=args.check)
            return
        if version==[0x4703,0x534c]:
            if args.folder:
                raise OSError("This desktop saves on the Tang. To use a PC folder, drop it onto Beacon Desktop.cmd.")
            local_input(serial,check=args.check)
            return
        if version==[0x4702,0x534c]:
            from .beacon import control,DEFAULT
            control(serial,args.folder or DEFAULT,check=args.check)
            return
        if args.folder:
            raise OSError("Use Beacon Desktop.cmd with this folder first.")
        with serial_input(serial) as uart:
            print("Connected to Beacon. Keyboard and mouse use USB UART B at 115200.")
            if not args.check:
                window(uart)
    except (OSError,ValueError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__=="__main__":
    main()
