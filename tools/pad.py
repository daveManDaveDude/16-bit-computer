"""Foreground-only keyboard and status panel for a physical G16 over ER1."""
import argparse
from collections import deque
from contextlib import suppress
import time

from .board import connect
from .fpga import BUILD


BINDINGS = {"left":1, "a":1, "right":2, "d":2, "space":4, "z":4,
            "return":4, "x":8, "shift_l":8, "shift_r":8, "p":16, "escape":32}


class Pad:
    """No keyboard hooks. Input comes solely from this window's Tk events."""
    def __init__(self, board):
        self.board = board
        self.held = {}
        self.pending = 0
        self.queue = deque()
        self.typing = False
        self.last = -1
        self.sent = self.char_time = 0

    def press(self, key, text=""):
        key = key.lower()
        if self.typing and key not in ("left","right","escape"):
            char = {"return":"\r","backspace":"\b"}.get(key,text.upper())
            if len(char)==1 and (char in "\r\b" or 32<=ord(char)<=95) and len(self.queue)<128:
                self.queue.append(ord(char))
            return
        if key in BINDINGS and key not in self.held:
            self.held[key] = BINDINGS[key]
            self.pending |= BINDINGS[key]

    def release(self, key):
        self.held.pop(key.lower(),None)

    def clear(self):
        self.pending = 0
        self.held.clear()
        self.queue.clear()
        self.board.keys(0)
        self.last = 0

    def poll(self, now):
        # A second binding of an already active control needs no new pulse.
        if self.last >= 0:
            self.pending &= ~self.last
        mask = self.pending
        for m in self.held.values():
            mask |= m
        if mask != self.last or now-self.sent>.075:
            # A press and release between callbacks still reaches a full frame.
            if mask | self.last != self.last or now-self.sent>=.022 or self.last<0:
                self.board.keys(mask)
                self.sent = now
                self.last = mask
                self.pending = 0
        if self.typing and self.queue and now-self.char_time>=.027:
            self.board.character(self.queue.popleft())
            self.char_time = now
        return max(0,self.last)


def window(board):
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("Genesis 16   /   Tang Nano 20K")
    root.resizable(False,False)
    root.configure(bg="#111419")
    pad = Pad(board)
    paper,muted,mint,ember = "#f6f7fb","#adb8c7","#64dfbe","#ffad70"

    def label(parent, msg, size=10, colour=paper, bold=False, mono=False):
        return tk.Label(parent,text=msg,anchor="w",bg=parent.cget("bg"),fg=colour,
                        font=("Consolas" if mono else "Segoe UI",size,"bold" if bold else "normal"))

    body = tk.Frame(root,bg="#111419",padx=24,pady=18)
    body.pack()
    top = tk.Frame(body,bg=body.cget("bg"))
    top.pack(fill="x")
    label(top,"GENESIS",16,ember,True).pack(side="left")
    label(top,"  16    /    FPGA controller",12,paper,True).pack(side="left")
    status = label(top,"●  Connected",10,mint,True)
    status.pack(side="right")
    info = label(body,"Use this window to play on the TV. Press Esc for Beacon OS.",10,muted)
    info.pack(anchor="w",pady=(10,17))
    row = tk.Frame(body,bg=body.cget("bg"))
    row.pack(fill="x")
    keys = []
    for i,(tag,name) in enumerate([("← A","Left"),("D →","Right"),("Space","Fire"),
                                   ("X","Flux"),("P","Pause"),("Esc","Desk")]):
        b = tk.Frame(row,bg="#202630",padx=5,pady=8)
        b.pack(side="left",padx=(0,6 if i<5 else 0))
        head = label(b,tag,11,paper,True)
        head.configure(width=8,anchor="center")
        head.pack()
        desc = label(b,name,9,muted)
        desc.configure(anchor="center")
        desc.pack()
        code = ("Left", "Right", "Return", "x", "p", "Escape")[i]
        for target in (b, head, desc):
            target.configure(cursor="hand2")
            target.bind("<ButtonPress-1>",lambda event, k=code: pad.press(k,k))
            target.bind("<ButtonRelease-1>",lambda event, k=code: pad.release(k))
        keys.append((b,head,desc))
    metrics = label(body,"",10,mint,mono=True)
    metrics.pack(fill="x",pady=(18,5))
    detail = label(body,"",10,muted,mono=True)
    detail.pack(fill="x")
    actions = tk.Frame(body,bg=body.cget("bg"))
    actions.pack(fill="x",pady=(16,0))
    frozen = False
    alive = True
    last_read = 0
    display = None

    def close():
        nonlocal alive
        if not alive:
            return
        alive = False
        with suppress(OSError):
            pad.clear()
            if frozen:
                board.control(0)
        root.destroy()

    def debug(k):
        nonlocal frozen, last_read
        root.focus_set()
        try:
            if k=="F5":
                frozen = not frozen
                board.control(1 if frozen else 0)
            else:
                if not frozen:
                    board.control(1)
                    frozen = True
                    board.wait_hold()
                if k=="F8" or board.cpu()["ir"]==2:
                    board.frame(max(0,pad.last))
                else:
                    board.step()
            freeze.configure(text="F5   Run" if frozen else "F5   Freeze")
            last_read = 0
        except (OSError,TimeoutError) as exc:
            messagebox.showerror("Genesis USB link",str(exc),parent=root)
            close()

    def button(text, code):
        control=tk.Button(actions,text=text,takefocus=False,command=lambda: debug(code),
                          width=12,pady=4,font=("Segoe UI",10,"bold"),relief="flat",borderwidth=0,
                          bg="#252d38",fg=paper,activebackground="#345249",activeforeground=mint,
                          cursor="hand2")
        control.pack(side="left",padx=(0,8))
        return control

    freeze=button("F5   Freeze","F5")
    button("F7   Step","F7")
    button("F8   Frame","F8")
    label(actions,"Alt+F4  Close",9,muted).pack(side="right")

    def press(e):
        if e.keysym in ("F5","F7","F8","F10"):
            debug(e.keysym)
            return "break"
        pad.press(e.keysym,e.char)

    def refresh():
        nonlocal last_read, display
        if not alive:
            return
        now = time.monotonic()
        try:
            mask = pad.poll(now)
            if mask != display:
                display = mask
                for i,(box,title,desc) in enumerate(keys):
                    on = mask>>i & 1
                    bg = "#345249" if on else "#202630"
                    box.configure(bg=bg)
                    title.configure(bg=bg,fg=mint if on else paper)
                    desc.configure(bg=bg,fg=paper if on else muted)
            if now-last_read>.125:
                last_read = now
                ports = board.ports()
                cpu = board.cpu()
                video = board.video()
                typing = bool(ports["port"] & 256)
                if pad.typing != typing:
                    pad.clear()
                    pad.typing = typing
                    keys[2][1].configure(text="Enter" if typing else "Space")
                    for i,active,inactive in ((2,"Submit","Fire"),(3,"Type X","Flux"),(4,"Type P","Pause")):
                        keys[i][2].configure(text=active if typing else inactive)
                info.configure(text="Orbit BASIC    Type RUN and press Enter. Esc returns to Beacon." if typing
                               else "Use this window to play on the TV. Press Esc for Beacon OS.")
                label_text = "●  Frozen" if frozen else "●  Connected" if root.focus_get() else "○  Click to play"
                problem = ports["errors"] or not ports["locked"]
                status.configure(text="Check FPGA" if problem else label_text,fg=ember if problem or frozen else mint)
                metrics.configure(text=f"PC {cpu['pc']:04X}   IR {cpu['ir']:04X}   A {cpu['a']:04X}   X {cpu['x']:04X}   SP {cpu['sp']:02d}   RP {cpu['rp']:02d}   FRAME {video['ticks']:05d}")
                detail.configure(text=f"{video['cost']:5d} instructions   {video['count']:3d} objects   Scan {video['picture']:04X}   FX {ports['effect']:02d}")
            root.after(9,refresh)
        except (OSError,TimeoutError) as exc:
            messagebox.showerror("Genesis USB link",str(exc),parent=root)
            close()

    root.bind("<KeyPress>",press)
    root.bind("<KeyRelease>",lambda e:pad.release(e.keysym))
    root.bind("<FocusOut>",lambda e:pad.clear() if e.widget==root and alive else None)
    root.protocol("WM_DELETE_WINDOW",close)
    root.after(0,refresh)
    root.mainloop()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    ap.add_argument("--load",action="store_true",help="configure SRAM before opening the controller")
    args = ap.parse_args()
    with connect(args.serial,BUILD/"genesis.fs" if args.load else None) as board:
        window(board)


if __name__ == "__main__":
    main()
