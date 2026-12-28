"""Opt-in boot image management for the external SPI NOR of a Tang Nano 20K."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from .fpga import BUILD, ROOT
from .tang import CHIP, Link, Tap, read_fs

REVERSE=bytes(int(f"{i:08b}"[::-1],2) for i in range(256))
SECTOR=4096
PAGE=256
MIB=1024*1024
NOR_ID=bytes.fromhex("0b4017")
CAPACITY=8*MIB
# The uncompressed GW2AR-18C stream and its enclosing 4 KiB sectors.
STREAM_SIZE=907418
WINDOW=(STREAM_SIZE+SECTOR-1)//SECTOR*SECTOR
SYNC=bytes.fromhex("a5c3060000000000081b")
PROFILES={
    "tv":("-audio","TV game with automatic HDMI sound"),
    "workshop":("","Workshop with replaceable cartridges and video-only output"),
    "beacon":("-beacon","Beacon 2 with HDMI sound and the PC system disc"),
    "station":("-station","Standalone Beacon with a local flash disc and USB input"),
}


class FlashReader:
    """GW2A JTAG to MSPI access via the existing D2XX transport. See Gowin UG290."""
    def __init__(self,tap):
        self.tap=tap

    def begin(self):
        if self.tap.register(0x11)!=CHIP:
            raise OSError("Expected GW2A(R)-18C on this debugger")
        self.tap.clear_sram()
        if self.tap.register(0x41)&0x2080:
            raise OSError("FPGA did not release the boot flash")

    def _transfer(self,request,count=0):
        # Run idle -> Capture-DR -> Exit1 -> Pause -> Exit2 -> Shift-DR.
        # SPI uses most significant bit first. Readback is one TCK late.
        self.tap.instruction(0x16)
        length=count+1 if count else 0
        raw=self.tap.shift(request.translate(REVERSE)+bytes(length),b"\x4b\x05\x15")
        if not count:
            return b""
        data=raw[len(request):]
        return bytes(REVERSE[a>>1]|(b&1) for a,b in zip(data,data[1:]))

    def identify(self):
        a=self._transfer(b"\x9f",3)
        if a!=self._transfer(b"\x9f",3) or a[0] in (0,255) or a[2] not in (0x16,0x17,0x18):
            raise OSError(f"Unknown or unstable flash ID {a.hex()}")
        return a

    def status(self):
        return self._transfer(b"\x05",1)[0]

    def sfdp(self):
        return self._transfer(bytes.fromhex("5a00000000"),128)

    def read(self,address,size):
        if not (0<=address and 0<size<=4096 and address+size<=16*MIB):
            raise ValueError("Bad SPI read range")
        return self._transfer(b"\x03"+address.to_bytes(3,"big"),size)

    def reload(self,code):
        print("Restarting from flash. Waiting for DONE...",flush=True)
        self.tap.instruction(0x3c)
        self.tap.instruction(2)
        # The FPGA clocks its own SPI controller here. A normal cold image
        # can still report 0x4460 after the old SRAM timeout has passed.
        time.sleep(2)
        self.tap.wait_status(0x208f,0x2000,timeout=10,interval=.1)
        actual=self.tap.register(0x13)
        if actual!=code:
            raise OSError(f"Reloaded USERCODE {actual:08X} differs from {code:04X}")
        print(f"FPGA reloaded from flash. DONE and USERCODE {actual:04X} verified.")


class BootFlash(FlashReader):
    """Restricted to 4 KiB erase and whole pages within the startup window."""
    def _allows(self,address,erase):
        return 0<=address<WINDOW

    def preflight(self):
        if self.identify()!=NOR_ID:
            raise OSError("Writing is supported on the tested 0B4017 flash only")
        # Check the basic parameter table for the geometry we use. This
        # rejects an unknown layout even on a part with the same JEDEC ID.
        table=self.sfdp()
        if (table[:4]!=b"SFDP" or table[8]!=0 or table[15]!=255 or table[11]<11
                or int.from_bytes(table[12:15],"little")!=48
                or int.from_bytes(table[52:56],"little")!=CAPACITY*8-1
                or table[76:78]!=b"\x0c\x20" or table[88]>>4!=8):
            raise OSError("Unexpected flash parameters. No write permitted.")
        if self.status()!=0 or self._transfer(b"\x35",1)[0]&0xc0:
            raise OSError("Flash is busy, protected or already write enabled. Protection will not be changed.")

    def _program(self,address,data):
        erase=data is None
        unit=SECTOR if erase else PAGE
        if (not self._allows(address,erase) or address%unit or
                (not erase and len(data)!=PAGE)):
            raise ValueError("Out of bounds or unaligned flash operation")
        request=(b"\x20" if erase else b"\x02")+address.to_bytes(3,"big")+(data or b"")
        if self.status()!=0:
            raise OSError(f"Unexpected status before programming {address:#08x}")
        try:
            self._transfer(b"\x06")
            if self.status()!=2:
                raise OSError("Write-enable latch did not set")
            self._transfer(request)
            stop=time.monotonic()+(3 if erase else .5)
            status=self.status()
            while status&1:
                if time.monotonic()>=stop:
                    raise TimeoutError(f"Flash busy timeout at {address:#08x}")
                time.sleep(.002)
                status=self.status()
            if status!=0:
                raise OSError(f"Flash rejected the operation at {address:#08x}")
        except BaseException:
            # Never leave the write-enable latch set on a rejected command.
            try:
                self._transfer(b"\x04")
            except OSError:
                pass
            raise

    def sector(self,address):
        return self.read(address,2048)+self.read(address+2048,2048)

    def replace(self,before,target):
        if len(before)!=CAPACITY or len(target)!=WINDOW:
            raise ValueError("Expected a full backup and one complete boot window")
        code=usercode(target)
        self.preflight()
        # Do not repeatedly erase the same image. Leave the first sector
        # and its sync word until last. Never issue a bulk erase.
        changes=[a for a in reversed(range(0,WINDOW,SECTOR))
                 if before[a:a+SECTOR]!=target[a:a+SECTOR]]
        if not changes:
            print("The startup configuration already matches. Skipped all writes.")
            return code
        print(f"Updating {len(changes)} changed sectors. Keep USB power connected.",flush=True)
        blank=b"\xff"*SECTOR
        for n,a in enumerate(changes,1):
            current=self.sector(a)
            if current!=before[a:a+SECTOR]:
                raise OSError(f"Flash changed since backup at {a:#08x}")
            if current!=blank:
                self._program(a,None)
                if self.sector(a)!=blank:
                    raise OSError(f"Erase verification failed at {a:#08x}")
            for p in reversed(range(a,a+SECTOR,PAGE)):
                data=target[p:p+PAGE]
                if data!=blank[:PAGE]:
                    self._program(p,data)
            if self.sector(a)!=target[a:a+SECTOR]:
                raise OSError(f"Sector readback failed at {a:#08x}")
            if n%10==0 or n==len(changes):
                print(f"Verified {n} of {len(changes)} sectors",flush=True)
        if collect(self,CAPACITY,2048,"Verify")!=target+before[WINDOW:]:
            raise OSError("Full flash verification failed")
        print("All 8 MiB verified, including the untouched region.",flush=True)
        return code


class SystemFlash(BootFlash):
    """Stage the system disc on unused pages. No erase or configuration writes."""
    def _allows(self,address,erase):
        from .station import BASE,END
        return not erase and BASE<=address<END

    def stage(self,before,disc):
        from .station import BASE,END,FILES,FILES_END,check_image
        if len(before)!=CAPACITY:
            raise ValueError("Expected a full backup before staging media")
        check_image(disc)
        self.preflight()
        if before[BASE:END]==disc:
            print("Resident system disc verified from both reads. Skipped all media writes.")
            return before
        blank=b"\xff"*PAGE
        if before[FILES:FILES_END]!=b"\xff"*(FILES_END-FILES):
            raise ValueError("Local file banks already contain data. Refusing a new disc.")
        # Only blank or already matching pages are allowed. A different
        # application may own the rest of this chip. Never assume it is empty.
        pages=[]
        for p in range(BASE,END,PAGE):
            want=disc[p-BASE:p-BASE+PAGE]
            have=before[p:p+PAGE]
            if have!=want:
                if have!=blank:
                    raise ValueError(f"Nonblank data at {p:#08x}. Refusing to overwrite it.")
                pages.append((p,want))
        # Commit the magic and CRC last, after reading back the body.
        for n,(address,want) in enumerate(pages,1):
            if self.read(address,PAGE)!=blank:
                raise OSError(f"Flash changed at {address:#08x}")
            self._program(address,want)
            if self.read(address,PAGE)!=want:
                raise OSError(f"System page failed verification at {address:#08x}")
            if n%128==0 or n==len(pages):
                print(f"Verified system page {n} of {len(pages)}",flush=True)
        expected=before[:BASE]+disc+before[END:]
        if collect(self,CAPACITY,2048,"Check disc")!=expected:
            raise OSError("Full flash readback after disc preparation failed")
        print("All 8 MiB verified. Startup and local file banks unchanged.",flush=True)
        return expected


def collect(chip,size,chunk,operation):
    image=bytearray()
    for address in range(0,size,chunk):
        length=min(size-address,chunk)
        part=chip.read(address,length)
        if len(part)!=length:
            raise OSError(f"Short SPI read at {address:#08x}")
        image.extend(part)
        if len(image)//MIB!=address//MIB or len(image)==size:
            print(f"{operation}  {len(image):,} of {size:,} bytes",flush=True)
    return bytes(image)


def fingerprint(serial):
    return sha256(serial.encode("ascii")).hexdigest()


def save_backup(data,jedec,serial,folder=ROOT/"backups"):
    if len(data)!=1<<jedec[2]:
        raise ValueError("Incomplete flash backup")
    now=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    location=folder/("tang-"+now)
    location.mkdir(parents=True,exist_ok=False)
    file=location/"startup.bin"
    info=dict(format=1,utc=now,device=CHIP,jedec=jedec.hex(),debugger=fingerprint(serial),
              size=len(data),sha256=sha256(data).hexdigest())
    for path,content in [(file,data),(file.with_suffix(".json"),json.dumps(info,indent=2).encode("ascii"))]:
        with path.open("xb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if path.read_bytes()!=content:
            raise OSError(f"Backup failed disk verification at {path}")
    print("Verified backup",file,flush=True)
    print("SHA-256",info["sha256"],flush=True)
    return file


def backup(chip,jedec,serial,folder=ROOT/"backups"):
    size=1<<jedec[2]
    first=collect(chip,size,2048,"Read")
    if collect(chip,size,2032,"Compare")!=first or chip.identify()!=jedec:
        raise OSError("Flash reads did not agree. No write will be attempted.")
    return save_backup(first,jedec,serial,folder),first


def usercode(data):
    """Reject a text .fs, a reversed SRAM stream or a mismatched device."""
    if (len(data)<STREAM_SIZE or data[:22]!=b"\xff"*22 or data[22:32]!=SYNC
            or data[64:68]!=bytes.fromhex("3b80083e")
            or data[STREAM_SIZE-30:STREAM_SIZE-24]!=bytes.fromhex("0a0000000000")
            or data[STREAM_SIZE-22:STREAM_SIZE]!=b"\xff"*8+b"\x08\0\0\0"+b"\xff"*10):
        raise ValueError("This is not a supported uncompressed Tang Nano 20K boot image")
    return int.from_bytes(data[STREAM_SIZE-24:STREAM_SIZE-22],"big")


def startup(profile):
    from .pack import board_image
    variant,_=PROFILES[profile]
    if profile in ("beacon","station"):
        # Both loaders need the desktop, Forge and artwork. Validate the
        # source media before opening the board for a startup change.
        from .desktop import check_media
        check_media()
    wire,code=board_image(variant)
    image=wire.translate(REVERSE)
    if len(image)!=STREAM_SIZE or usercode(image)!=code:
        raise ValueError("Inconsistent image size or USERCODE")
    return image


def load_backup_bytes(file,serial=None):
    info=json.loads(file.with_suffix(".json").read_text(encoding="ascii"))
    if (file.suffix.lower()!=".bin" or file.stat().st_size!=CAPACITY or not isinstance(info,dict)
            or info.get("format")!=1 or info.get("device")!=CHIP or info.get("jedec")!=NOR_ID.hex()
            or info.get("size")!=CAPACITY or not info.get("debugger")):
        raise ValueError("Expected a complete backup and its matching JSON file")
    if serial is not None and info["debugger"]!=fingerprint(serial):
        raise ValueError("Backup was taken on a different USB debugger")
    data=file.read_bytes()
    if len(data)!=CAPACITY or sha256(data).hexdigest()!=info.get("sha256"):
        raise ValueError("Corrupt backup. SHA-256 does not match.")
    return data


def load_backup(file,serial=None):
    data=load_backup_bytes(file,serial)
    usercode(data)
    return data


def choose_backup():
    import tkinter as tk
    from tkinter.filedialog import askopenfilename
    root=tk.Tk()
    root.withdraw()
    try:
        folder=ROOT/"backups"
        picked=askopenfilename(parent=root,title="Choose an original startup.bin backup",
                               initialdir=folder if folder.exists() else ROOT,
                               filetypes=[("Genesis backup","*.bin")])
        return Path(picked) if picked else None
    finally:
        root.destroy()


def update(action,target,*,serial=None,backup_file=None,folder=ROOT/"backups",disc=None):
    """Called only after a typed confirmation. Validate the device before changing SRAM."""
    if action not in ("backup","install","restore","prepare"):
        raise ValueError("Unknown flash operation")
    if action=="prepare" or disc is not None:
        from .station import image
        if action not in ("prepare","install") or disc!=image():
            raise ValueError("Expected the current Beacon system disc")
        if action=="install" and target!=startup("station"):
            raise ValueError("Expected the matching standalone configuration")
    if action in ("install","restore"):
        if len(target)!=STREAM_SIZE:
            raise ValueError("Unexpected startup image size")
        usercode(target)
    with Link("A",serial) as link:
        tap=Tap(link)
        tap.probe()
        if tap.register(0x11)!=CHIP:
            raise OSError("Wrong device for a startup update")
        if action=="restore":
            verified=load_backup(backup_file,link.serial)
            if verified[:STREAM_SIZE]!=target:
                raise ValueError("Backup changed after confirmation")
        prior=tap.register(0x13)
        chip=FlashReader(tap) if action=="backup" else BootFlash(tap)
        writing=verified_flash=False
        temporary=None
        for name in ("genesis-audio.fs","genesis.fs","beacon.fs","station.fs"):
            file=BUILD/name
            try:
                previous=read_fs(file)[1] if file.is_file() else None
            except (OSError,ValueError):
                # A missing or damaged local SRAM option cannot block recovery.
                continue
            if previous==prior:
                temporary=file
                break
        try:
            chip.begin()
            jedec=chip.identify()
            print(f"Detected SPI flash {jedec.hex().upper()}",flush=True)
            if jedec!=NOR_ID or chip.status()&3:
                raise OSError("Expected the idle 0B4017 flash with writes disabled")
            if action!="backup":
                chip.preflight()
            file,before=backup(chip,jedec,link.serial,folder)
            if action=="backup":
                return
            if load_backup_bytes(file,link.serial)!=before:
                raise OSError("Saved backup could not be revalidated")
            print("Recovery file",file,flush=True)
            if disc is not None:
                # Preparation promises to restart the existing boot stream.
                # Check it before the first possible system page write.
                if action=="prepare":
                    code=usercode(before)
                before=SystemFlash(tap).stage(before,disc)
                if action=="prepare":
                    print("Disc prepared. Restarting the existing startup image.")
                    writing=verified_flash=True
                    chip.reload(code)
                    return
            # Preserve any newer data sharing the last configuration sector.
            target=target+before[STREAM_SIZE:WINDOW]
            writing=True
            code=chip.replace(before,target)
            verified_flash=True
            chip.reload(code)
            print("Startup image ready. Power-cycle to check cold boot.")
        except BaseException:
            if verified_flash:
                print("Flash contents verified. Automatic startup could not be confirmed. "
                      "Check USB power and run python -m tools.tang before attempting another write.",
                      flush=True)
            elif writing:
                print("Update did not complete verification. Keep the backup. "
                      "Use Load HDMI Sound.cmd for a temporary boot and Restore Startup.cmd for recovery.",
                      flush=True)
            raise
        finally:
            # A read also requires clearing SRAM. On a backup or a failed
            # preflight resume a known cartridge, otherwise reload untouched flash.
            if not writing:
                if temporary:
                    tap.load(temporary)
                else:
                    tap.instruction(0x3c)
                    tap.instruction(2)


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    actions=ap.add_mutually_exclusive_group()
    actions.add_argument("--install",choices=PROFILES,help="install the selected boot image")
    actions.add_argument("--prepare-station",action="store_true",help="stage the local system disc only, keeping the current boot image")
    actions.add_argument("--backup",action="store_true",help="read the full flash twice and save a local copy")
    actions.add_argument("--restore",nargs="?",const="",metavar="STARTUP.BIN",help="restore a verified boot backup")
    actions.add_argument("--check",type=Path,metavar="STARTUP.BIN",help="check a backup offline")
    ap.add_argument("--serial",help="USB debugger serial number without channel suffix")
    args=ap.parse_args(argv)
    file=target=None
    disc=None
    if args.prepare_station or args.install=="station":
        from .station import image
        disc=image()
        print("Beacon system disc and examples in unused flash at 0x100000..0x160fff.")
        print("Reserve 0x200000..0x28ffff for the Tang's own files and preferences.")
        print("The PC folder stays separate. Keep USB power connected through full verification.")
    if args.check:
        data=load_backup(args.check)
        print(f"Verified {len(data):,} bytes, startup {usercode(data):04X}. No board access.")
        return
    if args.restore is not None:
        file=Path(args.restore) if args.restore else choose_backup()
        if not file:
            print("No backup selected. Nothing changed.")
            return
        target=load_backup(file)[:STREAM_SIZE]
        action="restore"
        print("Restore the boot area from",file)
    elif args.install:
        target=startup(args.install)
        action="install"
        print(PROFILES[args.install][1])
        if args.install=="beacon":
            print("At startup the Tang checks RAM and waits for Keyboard and Mouse.cmd.")
            print("Keep the extracted folder. The PC supplies the desktop and your files.")
    elif args.prepare_station:
        action="prepare"
    elif args.backup:
        action="backup"
    else:
        for profile in PROFILES:
            data=startup(profile)
            print(f"{profile:10} {usercode(data):04X}   {len(data):,} bytes")
        print("Offline preview only. Use --install station, --install beacon, --install tv, --install workshop, --backup or --restore.")
        return
    if target is not None:
        token=("FLASH" if action=="install" else "RESTORE")+f" {usercode(target):04X}"
        print(f"This replaces the persistent startup image in the first {STREAM_SIZE:,} bytes of flash.")
        print("A verified local backup will be made first. Keep power connected until verification finishes.")
    elif action=="prepare":
        token="PREPARE DISC"
        print("Back up all flash, prepare the local disc and restart. The boot image stays unchanged.")
    else:
        token="BACKUP"
        print("Read-only flash backup. The running cartridge will restart.")
    print("Close the controller and keyboard window. HDMI will go dark for several minutes.")
    print("Press Enter to cancel. No board access before confirmation.")
    if input(f"To proceed type {token} > ").strip()!=token:
        print("Cancelled. Nothing changed.")
        return
    if disc is not None:
        update(action,target,serial=args.serial,backup_file=file,disc=disc)
        if args.install=="station":
            print("After startup the desktop opens by itself. Keyboard and Mouse.cmd supplies input only.")
        return
    update(action,target,serial=args.serial,backup_file=file)
    if args.install=="beacon":
        print("After power-up run Keyboard and Mouse.cmd to open your desktop.")


if __name__=="__main__":
    try:
        main()
    except (EOFError,KeyboardInterrupt):
        raise SystemExit("Cancelled.")
    except (OSError,ValueError,KeyError) as exc:
        raise SystemExit(f"Startup operation stopped. {exc}") from exc
