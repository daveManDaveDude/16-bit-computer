"""One input-only UART window. Beacon reports which kind of mouse it needs."""
from contextlib import suppress
import time

from . import F4
from tools.desk import Inputs, encode, locate, report_hd, shortcut_mask
from tools.tang import Link
from d16.controls import Pad
from d16.board import report

DESK, LOADING, GAME = 0xbe, 0xc4, 0xd6
REVISION = [0x4704,0x534c]
RETURN = encode(bytes((0xd6,0,0,0,0,5)))


def identify(uart, timeout=.12):
    """Listen first. The older systems send successive tick numbers."""
    until = time.monotonic()+timeout
    history = b""
    while time.monotonic() < until:
        history = (history + uart.read())[-3:]
        if len(history) == 3 and history[0] in (DESK,LOADING,GAME) and len(set(history)) == 1:
            return history[0]
        time.sleep(.005)
    return None


class Bridge:
    """Poll status continuously. Neither input protocol carries a file or a loader."""
    def __init__(self, uart, mode):
        self.uart = uart
        self.game = Pad()
        self.mode = mode
        self.desk = Inputs(uart,hd=True) if mode==DESK else None
        self.last_point = None
        self.returns_left = 0
        self.last_packet = None
        self.send_at = self.exit_until = 0
        self.last_seen = time.monotonic()

    def release_all(self):
        if self.mode == DESK:
            self.desk.clear()
        elif self.mode == GAME:
            self.uart.write(self.game.clear())
        self.returns_left = 0
        self.exit_until = 0

    def status(self,now):
        raw = self.uart.read()
        if not raw or raw[-1] not in (DESK,LOADING,GAME):
            if now-self.last_seen > 2:
                raise OSError("No input reports from the Tang. Check USB and reopen Keyboard and Mouse.cmd.")
            return False
        self.last_seen = now
        mode = raw[-1]
        if mode == self.mode:
            return False
        if self.mode == DESK:
            self.last_point = self.desk.point
            self.desk = None
        if self.mode == GAME:
            self.returns_left = 0
        self.mode = mode
        self.last_packet = None
        self.exit_until = 0
        self.game.clear()
        if mode == DESK:
            self.desk = Inputs(self.uart,hd=True)
            self.desk.point = self.last_point
            self.returns_left = 0
        return True

    def press(self,key,char="",ctrl=False,shift=False):
        name=key.lower()
        if self.mode == DESK:
            if name=="f4":
                if not ctrl and name not in self.desk.held and len(self.desk.text)<128:
                    self.desk.held[name]=0
                    self.desk.text.append(F4)
            else:
                self.desk.press(key,char,ctrl,shift)
        elif name in ("f12","f8"):
            self.returns_left = 3
        elif self.mode == GAME:
            self.game.press(name)

    def release(self,key):
        if self.mode == DESK:
            self.desk.release(key)
        elif self.mode == GAME:
            self.game.release(key)

    def pump(self,now):
        if self.mode == DESK:
            return self.desk.poll(now)
        if self.mode == GAME and now>=self.exit_until:
            if self.returns_left:
                # A mode change acknowledges the return. On a dropped report
                # retry at most twice, only while the game is still talking.
                if self.returns_left==3 or now-self.last_seen<=.150:
                    self.uart.write(RETURN)
                    self.returns_left-=1
                    self.exit_until=now+.300
            else:
                # Held keys need only a keepalive. Never coalesce relative
                # turn deltas, one-shot commands or separate taps.
                event=self.game.turn or self.game.taps or self.game.command or self.game.warp
                packet=self.game.poll()
                if event or packet!=self.last_packet or now>=self.send_at:
                    self.uart.write(packet)
                    self.last_packet=packet
                    self.send_at=now+.070
        return 0,None


def window(bridge):
    import tkinter as tk
    from tkinter import messagebox
    root=tk.Tk()
    shortcuts=shortcut_mask(root.tk.call("tk","windowingsystem"))
    root.title("Beacon + D16  /  Tang keyboard and mouse")
    root.minsize(680,390)
    root.configure(bg="#141e31")
    pad=tk.Canvas(root,bg="#141e31",width=860,height=484,highlightthickness=0,takefocus=True)
    pad.pack(fill="both",expand=True)
    closing=focused=full=captured=False
    timer=None
    white,grey,mint,amber="#fffbed","#bccddd","#61ebbb","#ffcc70"

    def draw(event=None):
        w,h=pad.winfo_width(),pad.winfo_height()
        if w<100:return
        pad.delete("all")
        def text(x,y,s,size=11,colour=white,bold=False,anchor="center"):
            pad.create_text(x,y,anchor=anchor,text=s,fill=colour,
                font=("Segoe UI",size,"bold" if bold else "normal"))
        desk=bridge.mode==DESK
        loading=bridge.mode==LOADING
        tone=mint if desk else amber
        title="Beacon" if desk else "D16"
        status="Absolute pointer" if desk else "Switching" if loading else (
            "Mouse captured" if captured else "Click to capture")
        pad.create_rectangle(0,0,w,6,fill=tone,width=0)
        pad.create_rectangle(0,6,w,65,fill="#1d2c46",width=0)
        text(25,35,title,18,tone,True,"w")
        text(w-24,35,status if focused else "Click to focus",11,white,True,"e")
        text(w//2,h//2-90,"Tang Nano 20K    /    HDMI 2",10,grey,True)
        headline=("Keyboard and mouse" if desk else "Loading from Tang flash" if loading else "D16 controls")
        text(w//2,h//2-51,headline,23,white,True)
        if loading:
            text(w//2,h//2+16,"The Tang will switch the controls automatically.",12,grey)
        else:
            entries=([("F4","Launch D16"),("F5","Build and run"),("F12","Return to desktop")] if desk else
                     [("W A S D","Move"),("Mouse   /   ← →","Turn"),("Left click   /   Ctrl","Fire"),
                      ("Right click   /   E","Use"),("P   /   Tab","Menu   /   map"),("F12   /   F8","Back to Beacon")])
            for i,(label,hint) in enumerate(entries):
                x=w//2+(i%3-1)*205
                y=h//2+9+(i//3)*65
                pad.create_rectangle(x-96,y-22,x+96,y+34,width=1,fill="#1d2c46",outline="#344667")
                text(x,y-6,label,11,tone,True)
                text(x,y+16,hint,10,white)
        note=("Move over this window to point. Right click opens the Window menu." if desk else
              "Shift runs     1–6 weapons     F6 save in RAM     F9 restore     F7 sound" if not loading else
              "F12 returns to Beacon once the cartridge is ready.")
        text(w//2,h-59,note,10,grey)
        footer=("F11  Window" if full else "F11  Full screen") + (
            "       Esc  Release mouse       F1  Capture" if bridge.mode==GAME else
            "       Input only    •    Files stay on the Tang")
        text(w//2,h-27,footer,11,tone,True)

    def warp(x,y):
        pad.event_generate("<Motion>",warp=True,x=x,y=y)

    def capture(value):
        nonlocal captured
        captured=bool(value and focused and bridge.mode==GAME)
        pad.configure(cursor="none" if captured else "arrow")
        if captured:warp(pad.winfo_width()//2,pad.winfo_height()//2)
        draw()

    def focus(value):
        nonlocal focused
        if closing:return
        focused=value
        if not value:
            capture(False)
            with suppress(OSError):
                bridge.release_all()
        draw()

    def close():
        nonlocal closing
        if closing:return
        closing=True
        if timer is not None:root.after_cancel(timer)
        with suppress(OSError):
            bridge.release_all()
        root.destroy()

    def move(e):
        if focused and bridge.mode==DESK:
            bridge.desk.point=locate(e.x,e.y,pad.winfo_width(),pad.winfo_height(),True)

    def leave(e):
        if bridge.mode==DESK:
            bridge.desk.point=None

    def press(e):
        nonlocal full
        if not focused or e.state & shortcuts:return
        if e.keysym=="F11":
            full=not full
            root.attributes("-fullscreen",full)
            pad.focus_set()
            if bridge.mode==GAME:root.after(80,lambda:capture(full))
        elif bridge.mode==GAME and e.keysym in ("Escape","F1"):
            capture(False if e.keysym=="Escape" else not captured)
        else:
            bridge.press(e.keysym,e.char,bool(e.state&4),bool(e.state&1))
        return "break"

    def button(e):
        before=focused
        pad.focus_set()
        if not before:return
        if bridge.mode==GAME and not captured:
            capture(True)
        else:
            move(e)
            bridge.press("mouse"+str(e.num))

    def release(e):
        move(e)
        bridge.release("mouse"+str(e.num))

    def position(point):
        w,h=pad.winfo_width(),pad.winfo_height()
        sw,sh=min(w,h*16//9),min(h,w*9//16)
        return ((w-sw)//2+point[0]*sw//1280,(h-sh)//2+point[1]*sh//720)

    def poll():
        nonlocal timer
        timer=None
        if closing:return
        try:
            now=time.monotonic()
            if bridge.status(now):
                capture(bridge.mode==GAME)
                if focused and bridge.mode==DESK and bridge.last_point:
                    warp(*position(bridge.last_point))
            if focused:
                if captured and bridge.mode==GAME:
                    x,y=pad.winfo_width()//2,pad.winfo_height()//2
                    dx=pad.winfo_pointerx()-pad.winfo_rootx()-x
                    dy=pad.winfo_pointery()-pad.winfo_rooty()-y
                    if dx or dy:
                        bridge.game.turn+=round(dx*.72)
                        warp(x,y)
                mask,point=bridge.pump(now)
                pad.delete("pointer")
                if point:
                    x,y=position(point)
                    pad.create_oval(x-9,y-9,x+9,y+9,outline=amber if mask&128 else mint,
                                    width=2,tags="pointer")
        except OSError as exc:
            focus(False)
            messagebox.showerror("Tang USB input",str(exc),parent=root)
            close()
            return
        timer=root.after(10,poll)

    pad.bind("<Configure>",draw)
    pad.bind("<FocusIn>",lambda e:focus(True))
    pad.bind("<FocusOut>",lambda e:focus(False))
    pad.bind("<Motion>",move)
    pad.bind("<Leave>",leave)
    pad.bind("<MouseWheel>",lambda e:focused and bridge.mode==DESK and bridge.desk.scroll(e.delta))
    pad.bind("<ButtonPress>",button)
    pad.bind("<ButtonRelease>",release)
    root.bind("<KeyPress>",press)
    root.bind("<KeyRelease>",lambda e:bridge.release(e.keysym))
    root.protocol("WM_DELETE_WINDOW",close)
    pad.focus_set()
    draw()
    poll()
    root.mainloop()


def attach(serial, *, check=False, folder=None, required=False):
    """Use UART B only for the resident desktop. No files, clock or game data."""
    with Link("B",serial) as uart:
        mode=identify(uart,2 if required else .12)
        if mode is None:
            if required:
                raise OSError("No Beacon + D16 heartbeat on UART B.")
            return False
        if folder:
            raise OSError("The desktop uses Tang flash. Open Keyboard and Mouse.cmd without a folder.")
        if check:
            from tools.board import connect
            with connect(serial) as board:
                before=board.ask(0x5004)
                if before[5:]!=REVISION or mode==LOADING:
                    raise OSError("Wait for startup or a desktop switch to finish.")
                uart.write(report() if mode==GAME else report_hd())
                until=time.monotonic()+1
                while True:
                    now=board.ask(0x5004)
                    if now[4]!=before[4] and now[3]==before[3]:
                        break
                    if time.monotonic()>=until:
                        raise OSError("Tang did not accept the neutral input report.")
                    time.sleep(.01)
            print("Beacon + D16 accepted UART input.",flush=True)
        else:
            print("Beacon + D16 on the Tang. Sending keyboard and mouse input only.",flush=True)
            window(Bridge(uart,mode))
    return True
