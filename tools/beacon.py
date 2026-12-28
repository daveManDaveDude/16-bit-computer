"""USB disc service, desktop debugger and editor recovery for Beacon 2."""
import argparse
from dataclasses import dataclass
import struct
from pathlib import Path
import threading
import time

from genesis.glimmer import compile_file
from .board import connect,word_hash
from .fpga import BUILD,ROOT
from .desktop import check_media
from .pack import check_board
from .tang import Link, usb_pair
from .volume import Document,Volume,SLOT,MAX_TEXT,linked

BLOCK=struct.Struct("<32H")
META=struct.Struct("<8H")
DEFAULT=ROOT/"Beacon Files"


@dataclass(frozen=True)
class Response:
    block:bytes
    rev:int
    digest:int
    serial:int
    sector:int
    job:int
    ticket:int
    flags:int
    tag:int

    @classmethod
    def unpack(cls,value):
        if (value>>112)&65535!=0x4716:
            raise OSError("Genesis probe missing")
        packet=(value>>128).to_bytes(80,'little')
        r=cls(packet[:64],*META.unpack_from(packet,64))
        if r.tag!=0x4243 or r.rev!=0x0201:
            raise OSError("Use Beacon Desktop.cmd to load the desktop in temporary SRAM first.")
        return r

    @property
    def ready(self):return bool(self.flags&256)
    @property
    def busy(self):return bool(self.flags&512)
    @property
    def mounted(self):return bool(self.flags&1024)
    @property
    def local(self):return bool(self.flags&64)
    @property
    def mode(self):return self.flags>>11&3
    @property
    def failed(self):return bool(self.flags&8192)
    @property
    def options(self):return self.flags&63
    @property
    def status(self):return self.job>>4&15


class Desktop:
    def __init__(self,board):
        self.board=board
        self.message=self.exchange()
        self.previous=None
        self.sent_clock=-1
        self.heartbeat=0
        self.next_query=0
        self.error=None

    def exchange(self,cmd=0,arg=0,tag=0,block=b""):
        req=cmd<<544 | arg<<528 | tag<<512 | int.from_bytes(block,"little")
        value=self.board.tap.exchange(req<<207,96)>>1
        return Response.unpack(value)

    def wait(self,test,timeout=4):
        limit=time.monotonic()+timeout
        last=None
        while time.monotonic()<limit:
            r=self.exchange()
            if r.failed:
                raise OSError(f"SDRAM failed startup verification. Probe {self.board.ask(0x5005)}")
            if test(r) and last==r:
                self.message=r
                return r
            last=r
        raise TimeoutError(f"No stable Beacon reply, flags {last.flags:04x}, serial {last.serial}")

    def check(self):
        info=self.wait(lambda v:v.ready and not v.busy,8)
        print(f"Beacon 2 online. SDRAM passed 8 MiB. Mode {info.mode}. "
              f"System disc {'mounted' if info.mounted else 'waiting'}.",flush=True)
        return info

    def block(self,address,data=None):
        if not 0<=address<4194304 or address%32:
            raise ValueError("Use a 32-word aligned region in SDRAM")
        sector=address>>5
        write=data is not None
        if write and len(data)!=BLOCK.size:
            raise ValueError("Exactly 32 words are required")
        if write and not (address<0x4000 or 0x6000<=address<0x14000 or 0x20000<=address<0x30000):
            raise ValueError("Outside the USB mount area")
        cmd=0xb100 if write else 0xb102|(sector>>16)
        old=self.message.serial
        self.exchange(cmd,sector&65535,old,data or b'')
        r=self.wait(lambda v:not v.busy and v.serial!=old)
        words=BLOCK.unpack(r.block)
        if r.serial!=(old+1)&65535 or r.sector+(r.job>>8&1)*65536!=sector or word_hash(words)!=r.digest:
            raise OSError(f"Sector mismatch at {address:06x}")
        if write and data!=r.block:
            raise OSError(f"SDRAM readback failed at {address:06x}")
        return words

    def load(self,base,words):
        for pos in range(0,len(words),32):
            chunk=words[pos:pos+32]
            self.block(base+pos,BLOCK.pack(*chunk,*([0]*(32-len(chunk)))))

    def read(self,base,n):
        if n<=0:return []
        start=base&~31
        data=[]
        for i in range(start,base+n,32):
            data.extend(self.block(i))
        return data[base-start:base-start+n]

    def document(self,address):
        words=self.read(address,32)
        if not words[0]:return None
        if words[0]>MAX_TEXT+1:raise ValueError("Document too large")
        return Document.decode(words+self.read(address+32,words[0]))

    def editor_copy(self):
        """Read the gap buffer without mounting or making any host writes."""
        program=compile_file(ROOT/"desktop/main.gl")
        state=self.check()
        if not state.mounted:
            raise OSError("No mounted Beacon session")
        if self.read(0,16384)!=program.image.padded():
            raise OSError("This editor version differs from the running desktop. Use its matching release.")

        def position():
            info=self.wait(lambda v:v.ready and not v.busy,8)
            if not info.mounted or info.mode!=state.mode:
                raise OSError("The active program changed. Try the copy again.")
            def local(name):
                address=program.symbols[name][0]
                if info.mode:
                    return self.read(0x4000+address,1)[0]
                return self.board.read(address)
            n,p=local("length"),local("caret")
            if not local("warm") or not local("mounted") or not 0<=p<=n<=MAX_TEXT:
                raise OSError("Editor is still starting or has an invalid buffer")
            return n,p

        def copy():
            n,p=position()
            left=self.read(0x30000,p)
            right=self.read(0x30000+SLOT-n+p,n-p)
            return Document("Copy.txt",bytes(left+right).decode("ascii"))

        doc=copy()
        if doc!=copy():
            raise OSError("Editor changed during the copy. Try again when idle.")
        return doc

    def mount(self,disk):
        if self.message.local:
            raise OSError("The Tang is using local flash. Use Keyboard and Mouse.cmd for input.")
        self.disk=disk
        if self.check().mounted:
            # A reconnect must still match file slots from the running session.
            # Mount order can differ from alphabetical order after Save as.
            slots=[self.document(0x20000+i*SLOT) for i in range(8)]
            current=[x for x in slots if x]
            if set(disk.documents)!=set(current) or slots!=current+[None]*(8-len(current)):
                raise OSError("The PC folder differs from the mounted disc. "
                              "Reconnect with the matching folder or use Save Editor Copy.cmd "
                              "to recover the buffer before restarting.")
            disk.documents=current
        else:
            from .station import system_words
            for name,addr,words in system_words():
                print(f"Mounting {name} and verifying {len(words):,} words...",flush=True)
                self.load(addr,words)
            for i in range(8):
                words=disk.documents[i].encode() if i<len(disk.documents) else [0]
                self.load(0x20000+i*SLOT,words)
            self.exchange(0xb200,disk.settings,0xbec2)
            self.wait(lambda v:v.mounted)
            # Cross the boot loader's next SHOW and its SDRAM code swap.
            time.sleep(.05)
            self.wait(lambda v:v.mounted and v.ready and not v.busy)
        self.last_settings=disk.settings
        self.settings_delay=time.monotonic()+1
        print("Disc:",disk.folder,flush=True)
        self.service(time.monotonic())

    def service(self,now):
        # Called by the input window even when it no longer has focus.
        if now<self.next_query:return
        # A full ER1 scan shifts 768 bits. Keep four chances to renew the
        # three-second disc lease while idle. UART B forwards input separately.
        self.next_query=now+.750
        clock=time.localtime()
        value=clock.tm_hour*256+clock.tm_min
        if self.sent_clock!=value or now>=self.heartbeat:
            r=self.exchange(0xb201,value)
            self.sent_clock=value
            self.heartbeat=now+.5
        else:
            r=self.exchange()
        prev=self.previous
        self.previous=r
        if not r.ready or not r.mounted or r.busy:return
        if prev!=r:
            # Confirm a pending file operation promptly with a second scan.
            if r.status==1 or r.options!=self.last_settings:
                self.next_query=now+.040
            return
        self.message=r
        if r.status==1:
            ok=False
            try:
                doc=self.document(0x14000)
                if doc is None:
                    raise ValueError("Missing save buffer")
                confirmed=self.exchange()
                if confirmed.ticket!=r.ticket or confirmed.status!=1 or not confirmed.mounted:
                    raise OSError("Save cancelled before the transfer finished")
                self.disk.save((r.job&15)-1,doc)
                print(f"Saved {doc.name} ({len(doc.body)} bytes)",flush=True)
                ok=True
            except (OSError,ValueError) as exc:
                print("Save failed:",exc,flush=True)
            self.exchange(0xb202,r.ticket,0x600d if ok else 0)
            self.previous=None
        elif now>self.settings_delay and r.mode==0 and r.options!=self.last_settings:
            try:
                self.disk.preferences(r.options)
            except (OSError,ValueError) as exc:
                print("Could not save preferences:",exc,flush=True)
            self.last_settings=r.options


def recover(serial=None,folder=ROOT/"Recovered Files"):
    """Make a standalone text copy. Never overwrite a mounted document."""
    with connect(serial) as board:
        if board.ask(0x5004)[5:]==[0x4704,0x534c]:
            from dock.board import editor_copy
            doc=editor_copy(board)
        else:
            doc=Desktop(board).editor_copy()
    folder=Path(folder)
    if linked(folder):
        raise ValueError("Recovery folder must be a directory, not a link")
    folder.mkdir(exist_ok=True)
    stem=time.strftime("%Y%m%d-%H%M%S")
    for i in range(100):
        path=folder/(stem+(f"-{i:02d}" if i else "")+".txt")
        try:
            f=path.open("xb")
        except FileExistsError:
            continue
        try:
            with f:
                f.write(doc.body.encode("ascii"))
            if path.read_bytes()!=doc.body.encode("ascii"):
                raise OSError("Recovery copy did not verify")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        print(f"Saved {len(doc.body)} characters to {path}")
        return path
    raise OSError("No unused recovery filename")


def check_uart(board,uart,revision=0x4702):
    from .desk import report_hd
    before=board.ask(0x5004)
    if before[5:]!=[revision,0x534c]:
        raise OSError("No Beacon 2 input receiver")
    uart.write(report_hd())
    deadline=time.monotonic()+.5
    while time.monotonic()<deadline:
        after=board.ask(0x5004)
        if after[4]!=before[4] and after[3]==before[3]:
            return
    raise OSError("USB input handshake failed")


def control(serial=None,folder=DEFAULT,*,check=False,load=False,mount=False):
    if check and (load or mount):
        raise ValueError("Use --check alone or with --serial to inspect the running board.")
    if load and not mount:
        serial=usb_pair(serial)
    if load:
        disk=Volume(folder)
        check_board("-beacon")
        check_media()
    with connect(serial,BUILD/"beacon.fs" if load else None) as board:
        work=Desktop(board)
        if check:
            work.check()
            with Link("B",board.tap.link.serial) as uart:
                check_uart(board,uart,0x4703 if work.message.local else 0x4702)
            return
        if not load:
            if work.message.local:
                raise OSError("The Tang is using local flash. Run Keyboard and Mouse.cmd for input.")
            disk=Volume(folder)
        work.mount(disk)
        if not mount:
            from .desk import window
            with Link("B",board.tap.link.serial) as uart:
                check_uart(board,uart)
                done=threading.Event()

                def serve():
                    try:
                        while not done.wait(.02):
                            work.service(time.monotonic())
                    except (OSError,ValueError) as exc:
                        work.error=exc

                # Disk traffic on A must never block mouse releases on B.
                worker=threading.Thread(target=serve,name="Beacon disc")
                worker.start()
                try:
                    window(uart,work)
                finally:
                    done.set()
                    worker.join()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--load",action="store_true",help="replace volatile SRAM with Beacon 2")
    ap.add_argument("--serial")
    ap.add_argument("--recover",action="store_true",help="read the current editor to a new file in Recovered Files")
    ap.add_argument("--folder",default=DEFAULT)
    ap.add_argument("--check",action="store_true",help="check status without mounting a drive or starting input")
    ap.add_argument("--mount",action="store_true",help="mount files and return without a control window")
    args=ap.parse_args()
    try:
        if args.recover:
            if args.load or args.mount or args.check or args.folder!=DEFAULT:
                ap.error("use --recover alone or with --serial")
            recover(args.serial)
            return
        control(args.serial,args.folder,check=args.check,load=args.load,mount=args.mount)
    except (OSError,ValueError) as exc:
        raise SystemExit(f"Beacon: {exc}") from exc


if __name__=="__main__":
    main()
