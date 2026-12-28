"""Read-only diagnostics and recovery for the resident hardware."""
from dataclasses import dataclass
from hashlib import sha256
from zipfile import ZipFile
import argparse
import json
import time

from tools.board import connect
from tools.fpga import BUILD, ROOT
from tools.tang import parse_fs
from tools.volume import Document, MAX_TEXT, SLOT, SLOTS
from . import WORK, rtl
from .controls import REVISION


def hardware():
    """Validate the generic bitstream and its complete input list."""
    archive=ROOT/"release"/"Genesis16.zip"
    image,manifest=WORK/"dock.fs",WORK/"board.json"
    if not image.exists() and not manifest.exists() and archive.exists():
        # A clean Git checkout includes the release but no generated tables.
        # Restore only named public artifacts, with no overwrite of local builds.
        from tools.desktop import MEDIA_FILES
        common = ["station-loader.hex","disc.json","beacon-os.json","fabric.json"]
        common += [name+".hex" for name in MEDIA_FILES]
        paths = [image,manifest]+[BUILD/name for name in common]
        paths = [p for p in paths if not p.exists()]
        with ZipFile(archive) as mirror:
            try:
                sums={k:v for v,k in (line.split("  ",1) for line in
                      mirror.read("Genesis16/SHA256SUMS.txt").decode("ascii").splitlines())}
                files={}
                for path in paths:
                    name=path.relative_to(ROOT).as_posix()
                    content=mirror.read("Genesis16/"+name)
                    if sha256(content).hexdigest()!=sums[name]:
                        raise OSError(f"Release readback failed for {name}")
                    files[path]=content
            except KeyError as exc:
                raise OSError("Use the full resident release or build with tools.desktop and dock.rtl.") from exc
        WORK.mkdir(exist_ok=True,parents=True)
        for path,content in files.items():
            with path.open("xb") as output:
                output.write(content)
    info=json.loads(manifest.read_bytes())
    if set(info["inputs"])!=set(rtl.INPUTS) or any(rtl.digest(p)!=v for p,v in info["inputs"].items()):
        raise OSError("The resident hardware changed. Run python -m dock.rtl.")
    if rtl.digest(image)!=info["bitstream"]:
        raise OSError("Resident bitstream does not match the build manifest")
    wire,code=parse_fs(image.read_bytes())
    return image,wire,code


@dataclass(frozen=True)
class Status:
    ready:bool
    mounted:bool
    playing:bool
    slot:bool
    damaged:bool
    reading:bool
    idle:bool
    artwork:bool
    progress:int
    mode:int
    pass_id:int
    save:int
    options:int
    ticket:int
    errors:int
    pages:int
    meter:int

    @property
    def home(self):
        return (self.ready and self.mounted and self.artwork and self.idle and not self.slot
                and self.mode==0 and self.pass_id==3 and self.save!=1 and not self.errors)


def status(board):
    lo,mid,hi,flags,ticket,cpu,tag=board.ask(0x5005)
    if tag!=0x4243:
        raise OSError("No resident Beacon probe")
    packed=lo | mid<<16 | hi<<32
    return Status(*(bool(flags & (1<<i)) for i in (1,2,4,5,6,7,8,9)),
                  flags>>10,(packed>>40)&3,(packed>>38)&3,(packed>>34)&15,packed>>42,
                  ticket,(cpu>>13)|(flags&1), (packed>>15)&2047, lo&4095)


def wait_home(board,timeout=10):
    if board.ask(0x5004)[5:]!=REVISION:
        raise OSError("Expected the resident Beacon + D16 build")
    until=time.monotonic()+timeout
    while True:
        info=status(board)
        if info.home:
            return info
        fault = {
            60:"The Tang could not identify its 0B4017 flash.",
            61:"The resident disc is absent or failed its checksum. Verify the staging step.",
            62:"Beacon could not read either copy of a saved file. Keep the flash backup.",
        }.get(info.progress)
        if fault:
            raise OSError(fault)
        if info.errors:
            raise OSError(f"Hardware error on the Tang. {info}")
        if time.monotonic()>until:
            raise OSError("Return with F12 and wait for any save to finish before retrying.")
        time.sleep(.03)


def field(board):
    flags,events,lo,hi,p,q,ticks=board.ask(0x5001)
    return dict(flags=flags,events=events,screen=lo|(hi<<16),signature=p|(q<<16),ticks=ticks)


def read(board,base,length):
    """Read the document table or live gap buffer. No write operation exists."""
    if length<0 or base<0x20000 or base+length>0x34000:
        raise ValueError("Outside the editor and document area")
    result=[]
    for word in range(base//2,(base+length+1)//2):
        command=0x8000+(word-0x10000) if word<0x18000 else 0x2000+(word-0x18000)
        # A fast SDRAM hit can coincide with the probe's empty response
        # slot. Repeat that read-only command, never use an untagged word.
        for attempt in range(12):
            reply=board.ask(command)
            a,b,echo,_,_,_,tag=reply
            if echo==command and tag==0x44a1:
                break
            if any(reply):
                raise OSError(f"Unexpected desktop response at {command:04x}")
        else:
            raise OSError("No tagged response from the desktop. Return to Beacon and try again.")
        result.extend((a,b))
    start=base & 1
    return result[start:start+length]


def snapshot(board):
    def capture():
        state=wait_home(board)
        files=[]
        for slot in range(SLOTS):
            addr=0x20000+slot*SLOT
            words=read(board,addr,32)
            if not words[0]:continue
            if words[0]>MAX_TEXT+1:
                raise ValueError("Unexpected document length")
            files.append(Document.decode(words+read(board,addr+32,words[0])))
        return files,state.options,state.ticket
    first=capture()
    if first!=capture() or wait_home(board).ticket!=first[-1]:
        raise OSError("Files changed during export. Try again after saving.")
    return first[:2]


def editor_copy(board):
    from .software import desktop
    symbols=desktop().symbols
    def capture():
        wait_home(board)
        def value(k):
            return board.read(symbols[k][0])
        n,p=value("length"),value("caret")
        if not value("warm") or not value("mounted") or not 0<=p<=n<=MAX_TEXT:
            raise OSError("The active editor has not finished starting")
        body=read(board,0x30000,p)+read(board,0x30000+SLOT-n+p,n-p)
        return Document("Copy.txt",bytes(body).decode("ascii"))
    text=capture()
    if text!=capture():
        raise OSError("The editor changed during recovery")
    return text


def safe_to_restart(board):
    """Only called by explicit loaders, never by the keyboard bridge."""
    from .software import desktop
    symbols=desktop().symbols
    wait_home(board)
    if any(board.read(symbols[k][0]) for k in ("changed","task","modal")):
        raise OSError("Save your document and dismiss any dialogs before restarting.")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    args=ap.parse_args()
    with connect(args.serial,wait_startup=True) as target:
        live=target.ask(0x5004)
        if live[5:]!=REVISION:
            raise SystemExit("Start the Beacon + D16 image first")
        print(status(target))
        print(field(target))
        print(f"UART {live[0]>>8:02X}   accepted {live[4]}   rejected {live[3]}")
