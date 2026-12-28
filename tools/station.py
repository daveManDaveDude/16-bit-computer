"""Build the resident Beacon disc. Only shipped examples, never the PC folder."""
import argparse
import struct
import tempfile
from pathlib import Path

from .desktop import check_media, examples
from .fpga import BUILD, ROOT
from .volume import Document, SLOT, SLOTS, linked

BASE=0x100000
SIZE=0x60000
END=BASE+SIZE+4096
FILES=0x200000
FILES_END=FILES+0x90000
MAGIC=0x42324401
FILE_MAGIC=0x42434610


def crc(data):
    """CRC-32/MPEG-2, non-reflected, initial state all ones, no final XOR."""
    table=[]
    for i in range(256):
        value=i<<24
        for _ in range(8):
            value=((value<<1)&0xffffffff)^(0x04c11db7 if value>>31 else 0)
        table.append(value)
    value=0xffffffff
    for b in data:
        value=((value<<8)&0xffffffff)^table[(value>>24)^b]
    return value


def system_words():
    """These are the same G16 addresses and words used by the USB disc."""
    check_media()
    for name,addr in (("beacon",0),("forge",0x6000),("program",0x8000),
                      ("sky",0xc000),("wallpaper",0x10000)):
        words=[int(x,16) for x in (BUILD/(name+".hex")).read_text().split()]
        if name=="forge":
            words.extend([1]*(8192-len(words)))
        if name in ("sky","wallpaper"):
            words=[sum(words[i+j]<<(j*4) for j in range(4)) for i in range(0,57600,4)]
        if len(words)!={"beacon":16384,"forge":8192,"program":8192,
                        "sky":14400,"wallpaper":14400}[name]:
            raise ValueError(f"Invalid length for {name}")
        yield name,addr,words


def image():
    words=[0]*(SIZE//2)
    for _,addr,data in system_words():
        words[addr:addr+len(data)]=data
    for i,(name,body) in enumerate(examples().items()):
        addr=0x20000+i*SLOT
        data=Document(name,body).encode()
        words[addr:addr+len(data)]=data
    # Each successive x32 SDRAM word goes over SPI MSB first. The G16
    # fetches the low half of that word at its even addresses.
    payload=struct.pack(">"+str(len(words)//2)+"I",
                        *(lo | hi<<16 for lo,hi in zip(words[::2],words[1::2])))
    if len(payload)!=SIZE:
        raise ValueError("Wrong size for system disc")
    return payload+struct.pack(">II",MAGIC,crc(payload))+b"\xff"*(4096-8)


def check_image(data):
    if (len(data)!=END-BASE or data[SIZE:SIZE+8]!=struct.pack(">II",MAGIC,crc(data[:SIZE]))
            or data[SIZE+8:]!=b"\xff"*(4096-8)):
        raise ValueError("Damaged or unsupported Beacon flash disc")


def unpack(data):
    """Turn the high-half-first SPI stream into little-addressed G16 words."""
    return [w for lo,hi in struct.iter_unpack(">HH",data) for w in (hi,lo)]


def record(raw,slot):
    """Decode the most recent valid copy, using the same rollover rule as RTL."""
    if not 0<=slot<=SLOTS:
        raise ValueError("Invalid local slot")
    best=None
    damaged=False
    for side in (0,1):
        start=FILES+(slot<<16)+(side<<15)
        mark,version,value,complement=struct.unpack_from(">IIII",raw,start)
        if (mark!=FILE_MAGIC+slot or (version>>16)!=((version^0xffff)&0xffff) or
                (value^complement)!=0xffffffff):
            continue
        version&=0xffff
        if slot==0:
            if value>=64 or value&3==3:
                continue
            item=value
        else:
            data=raw[start+4096:start+20480]
            if crc(data)!=value:
                damaged=True
                continue
            item=Document.decode(unpack(data))
        if best is None or ((version-best[0])&0xffff)<0x8000:
            best=version,side,item
    if best is None and damaged:
        raise ValueError(f"No intact snapshot for slot {slot}")
    return best


def backup_data(path):
    # A backup taken after an interrupted boot update may have an invalid
    # configuration. File recovery only needs the verified dump and disc.
    from .flash import load_backup_bytes
    raw=load_backup_bytes(path)
    check_image(raw[BASE:END])
    return raw


def from_backup(path):
    raw=backup_data(path)
    words=unpack(raw[BASE+0x40000:BASE+SIZE])
    files=[]
    for i in range(SLOTS):
        saved=record(raw,i+1)
        if saved:
            files.append(saved[2])
        elif words[i*SLOT]:
            files.append(Document.decode(words[i*SLOT:(i+1)*SLOT]))
    prefs=record(raw,0)
    return files,prefs[2] if prefs else 0


def snapshot(serial=None):
    """Read a stable pair of saved file sets without mounting or stopping the G16."""
    from .board import connect
    from .beacon import Desktop
    with connect(serial,wait_startup=True) as board:
        revision=board.ask(0x5004)[5:]
        if revision==[0x4704,0x534c]:
            from dock.board import snapshot as resident
            return resident(board)
        if revision!=[0x4703,0x534c]:
            raise OSError("Start the standalone Beacon desktop first.")
        computer=Desktop(board)
        def capture():
            state=computer.check()
            if not state.local or not state.mounted or state.status==1:
                raise OSError("Wait for the local disc to finish starting or saving.")
            docs=[computer.document(0x20000+i*SLOT) for i in range(SLOTS)]
            return [doc for doc in docs if doc],state.options,state.ticket
        first=capture()
        if first!=capture():
            raise OSError("The local disc changed during export. Try again after saving.")
        final=computer.check()
        if (not final.local or not final.mounted or final.status==1 or
                (final.options,final.ticket)!=first[1:]):
            raise OSError("The local disc changed during export. Try again after saving.")
        return first[:2]


def export(files,options,root=ROOT/"Recovered Files"):
    """Create a new PC disc with no overwrites or path interpreted from a guest."""
    if len(files)>SLOTS or len({doc.name.lower() for doc in files})!=len(files):
        raise ValueError("The saved file names must be distinct")
    if linked(root) or not 0<=options<64 or options&3==3:
        raise ValueError("Invalid export directory or preferences")
    root.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="Tang-",dir=root))
    items=[(doc.name,doc.body) for doc in files]+[(".beacon-prefs",str(options))]
    for name,body in items:
        path=folder/name
        with path.open("xb") as out:
            out.write(body.encode("ascii"))
        if path.read_bytes()!=body.encode("ascii"):
            raise OSError(f"Copy failed for {name}")
    print(f"Verified {len(files)} documents and preferences in {folder}")
    return folder


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument("--inspect",type=Path,metavar="STARTUP.BIN",help="inspect a full flash backup offline")
    mode.add_argument("--copy",action="store_true",help="copy saved files from a live standalone desktop")
    mode.add_argument("--recover",type=Path,metavar="STARTUP.BIN",help="recover saved files from a full backup offline")
    ap.add_argument("--serial",help="select USB debugger for --copy")
    args=ap.parse_args()
    if args.serial and not args.copy:
        ap.error("Use --serial with --copy")
    if args.copy:
        export(*snapshot(args.serial))
    elif args.recover:
        export(*from_backup(args.recover))
    elif args.inspect:
        raw=backup_data(args.inspect)
        for slot in range(9):
            chosen=record(raw,slot)
            if chosen:
                version,side,item=chosen
                print(slot,"AB"[side],version,item if slot==0 else (item.name,len(item.body)))
    else:
        data=image()
        check_image(data)
        print(f"System disc {SIZE:,} bytes + trailer, CRC {crc(data[:SIZE]):08X}. No USB access.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError) as exc:
        raise SystemExit(f"Beacon flash disc: {exc}") from exc
