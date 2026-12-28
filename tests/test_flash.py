"""Offline flash tests. No D2XX access. Decode actual FTDI byte streams on a fake chip."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import flash


SFDP=bytes.fromhex(
    "53464450060101ff00060110300000ff0b000103900000ffffffffffffffffff"
    "ffffffffffffffffffffffffffffffffe520f1ffffffff0344eb086b083b80bb"
    "eeffffffffff00ffffff00ff0c200f5210d800ff4f4acdfe82e61447a8b3973d"
    "7a757a75f7b3d55c00b64dffe8100000ffffffffffffffffffffffffffffffff")
FLIP=bytes(sum((v>>n&1)<<(7-n) for n in range(8)) for v in range(256))


def image(code):
    data=bytearray([255])*flash.CAPACITY
    data[22:32]=bytes.fromhex("a5c3060000000000081b")
    data[64:68]=bytes.fromhex("3b80083e")
    data[907388:907396]=bytes.fromhex("0a0000000000")+code.to_bytes(2,"big")
    data[907404:907408]=bytes.fromhex("08000000")
    # Mark both the partial sector and a sector far beyond it.
    data[907501:907504]=b"END"
    data[-3:]=b"XYZ"
    return bytes(data)


class Cable:
    serial="virtual"
    jedec=bytes.fromhex("0b4017")
    device=0x81b
    status=status2=0
    flags=0x6020
    params=SFDP
    refusal=bad_program=bad_erase=False
    allow_disc=False
    allow_dock=False
    def __init__(self,data):
        self.data=bytearray(data)
        self.enabled=False
        self.writes=[]
        self.enables=self.reboots=self.busy=0
        self.pending=None
        self.code=flash.usercode(data)

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        pass

    def spi(self,body):
        opcode=body[0]
        p=int.from_bytes(body[1:4],"big")
        if opcode==0x05:
            if self.busy:
                self.busy-=1
                return bytes([1])
            return bytes([self.status|2*int(self.enabled)])
        if opcode==0x35:
            return bytes([self.status2])
        if opcode==0x9f:
            return self.jedec
        if opcode==0x5a:
            assert body[:5]==bytes.fromhex("5a00000000")
            return self.params
        if opcode==0x03:
            return bytes(self.data[p:p+len(body)-5])
        if opcode==6:
            assert len(body)==1 and not self.enabled
            self.enabled=not self.refusal
            self.enables+=1
            return
        if opcode==4:
            assert len(body)==1
            self.enabled=False
            return
        assert not self.busy and self.enabled
        assert (p<909312 or (self.allow_disc and opcode==2 and 0x100000<=p<0x161000)
                or (self.allow_dock and opcode==2 and
                    (0x290000<=p<0x2f1000 or 0x300000<=p<0x800000)))
        self.enabled=False
        self.busy=1
        self.writes.append((opcode,p))
        if opcode==0x20:
            assert len(body)==4 and p%4096==0
            if not self.bad_erase:
                self.data[p:p+4096]=b"\xff"*4096
        elif opcode==0x02:
            assert len(body)==260 and p%256==0
            if not self.bad_program:
                for i,value in enumerate(body[4:]):
                    self.data[p+i]&=value
        else:
            raise AssertionError(f"Unexpected SPI operation {opcode:02x}")

    def write(self,stream):
        assert self.pending is None
        if stream.startswith(bytes.fromhex("4b03031b06")):
            assert len(stream)==12 and stream[8]==(3|stream[5]&128)
            self.ir=stream[5]
            if self.ir==0x15:
                self.flags|=128
            elif self.ir==0x05:
                self.flags=160
            elif self.ir==0x3a:
                self.flags&=~128
            elif self.ir==0x3c:
                self.reboots+=1
                self.flags=0x6020
                self.code=flash.usercode(self.data)
            else:
                assert self.ir in (2,9,17,19,22,65)
            return
        # Seven bits followed by one bit clocked with TMS raised.
        assert stream[-10:-8]==b"\x3b\x06" and stream[-7:-5]==b"\x6b\0"
        assert stream[-4:]==bytes.fromhex("4b010187")
        last=stream[-8]&127|stream[-5]&128
        body=stream[3:-10]
        if body:
            assert body[0]==0x39 and len(body)==int.from_bytes(body[1:3],"little")+4
            body=body[3:]
        body+=bytes([last])
        if self.ir==22:
            assert stream[:3]==b"\x4b\x05\x15"
            response=self.spi(body.translate(FLIP))
            out=bytes(len(body))
            if response is not None:
                # TDO lags TDI by one bit. Pad the wire reply at both ends.
                val=int.from_bytes(response.translate(FLIP),"little")<<1
                out=val.to_bytes(len(response)+1,"little").rjust(len(body),b"\0")
        else:
            assert stream[:3]==b"\x4b\x02\x01" and len(body)==4
            out={17:self.device,19:self.code,65:self.flags}[self.ir].to_bytes(4,"little")
        self.pending=out[:-1]+bytes([out[-1]<<1&255,out[-1]&128])

    def read(self,size):
        out=self.pending
        self.pending=None
        assert len(out)==size
        return out


def roundtrip(old,new,disc=None):
    cable=Cable(old)
    cable.allow_disc=disc is not None
    after_media=old
    if disc is not None:
        from tools.station import BASE,END
        after_media=old[:BASE]+disc+old[END:]
    with tempfile.TemporaryDirectory() as base,patch.object(flash,"Link",return_value=cable):
        folder=Path(base)
        flash.update("install",new,folder=folder,disc=disc)
        expected=new+after_media[len(new):]
        assert cable.data==expected
        saved,=folder.glob("*/startup.bin")
        assert flash.load_backup(saved,cable.serial)==old
        count=len(cable.writes)
        if new!=old[:len(new)]:
            assert count
            if new[:flash.SECTOR]!=old[:flash.SECTOR]:
                assert cable.writes[-1]==(2,0)
        assert cable.reboots==1
        flash.update("restore",old[:flash.STREAM_SIZE],backup_file=saved,folder=folder)
        # Restoring a boot image must never roll back newer files or erase
        # the newly staged system disc.
        assert cable.data==after_media and cable.reboots==2
        assert sum(1 for _ in folder.glob("*/startup.bin"))==2
    print("PASS simulated install and restore, every byte as expected.",count,
          "erase/page operations to install,",len(cable.writes)-count,"to restore")


class FlashTests(unittest.TestCase):
    def setUp(self):
        self.old=image(0xc895)
        self.cable=Cable(self.old)
        self.nor=flash.BootFlash(flash.Tap(self.cable))
        self.nor.begin()
        self.target=image(0xd863)[:flash.WINDOW]

    def test_confirmation_before_usb(self):
        with patch.object(flash,"Link",side_effect=AssertionError("Unexpected USB access")), \
             patch.object(flash,"startup",return_value=self.target[:flash.STREAM_SIZE]), \
             redirect_stdout(StringIO()):
            for reply in ("","yes","FLASH","FLASH 19F8","RESTORE D863","flash d863"):
                with patch("builtins.input",return_value=reply):
                    flash.main(["--install","tv"])
            flash.main([])

    def test_beacon_requires_media_and_matching_code_before_usb(self):
        boot=image(0x650b)[:flash.STREAM_SIZE]
        wire=boot.translate(FLIP)
        with patch.object(flash,"Link",side_effect=AssertionError("Unexpected USB access")), \
             patch("tools.pack.board_image",return_value=(wire,0x650b)) as board, \
             patch("tools.desktop.check_media") as media:
            self.assertEqual(flash.startup("beacon"),boot)
            media.assert_called_once_with()
            board.assert_called_once_with("-beacon")
            board.return_value=(wire,0xd863)
            with self.assertRaisesRegex(ValueError,"USERCODE"):
                flash.main(["--install","beacon"])
            media.side_effect=ValueError("Incomplete system disc")
            with self.assertRaisesRegex(ValueError,"Incomplete system disc"):
                flash.main(["--install","beacon"])

    def test_beacon_confirmation_is_specific_to_the_build(self):
        boot=image(0x650b)[:flash.STREAM_SIZE]
        with patch.object(flash,"Link",side_effect=AssertionError("Unexpected USB access")), \
             patch.object(flash,"startup",return_value=boot),patch.object(flash,"update") as update, \
             redirect_stdout(StringIO()):
            for reply in ("","FLASH D863","RESTORE 650B","FLASH 650B"):
                with patch("builtins.input",return_value=reply):
                    flash.main(["--install","beacon","--serial","virtual"])
                if reply!="FLASH 650B":
                    update.assert_not_called()
            update.assert_called_once_with("install",boot,serial="virtual",backup_file=None)

    def test_unchanged(self):
        self.assertEqual(self.nor.replace(self.old,self.old[:flash.WINDOW]),0xc895)
        self.assertFalse(self.cable.enables)

    def test_slow_boot_and_wrong_image(self):
        # Reproduce the temporary status seen on a real MSPI reload, without
        # waiting in real time. Readback and a successful boot are distinct.
        elapsed=0
        def advance(seconds):
            nonlocal elapsed
            elapsed+=seconds
            self.cable.flags=0x4460 if elapsed<3.8 else 0x6020
        with patch("time.sleep",advance),patch("time.monotonic",side_effect=lambda:elapsed):
            self.nor.reload(0xc895)
            self.assertGreaterEqual(elapsed,3.8)
            with self.assertRaisesRegex(OSError,"USERCODE"):
                self.nor.reload(0xd863)
        self.assertFalse(self.cable.enables)

    def test_reload_stuck(self):
        with patch("time.sleep",side_effect=lambda n:setattr(self.cable,"flags",0x4460)), \
             patch("time.monotonic",side_effect=[1,2,13]):
            with self.assertRaisesRegex(OSError,"timeout.*4460"):
                self.nor.reload(0xc895)
        self.assertFalse(self.cable.enables)

    def test_reject_protected_and_wrong_chips(self):
        for field,wrong in (("status",4),("status",2),("status",1),("status2",64),
                            ("status2",128),("jedec",b"\x0b@\x16"),("params",bytes(128))):
            with self.subTest(field=field),patch.object(self.cable,field,wrong),self.assertRaises(OSError):
                self.nor.replace(self.old,self.target)
        with patch.object(self.cable,"device",0x081a),self.assertRaises(OSError):
            self.nor.begin()
        self.assertEqual(self.cable.enables,0)

    def test_bounds(self):
        for address,body in [(1,None),(-4096,None),(909312,None),(25,bytes(256)),(0,b"short"),(909312,bytes(256))]:
            with self.assertRaises(ValueError):
                self.nor._program(address,body)
        for payload in (bytes(flash.WINDOW),self.target[1:],self.target[::-1],self.target.translate(FLIP)):
            with self.assertRaises(ValueError):
                self.nor.replace(self.old,payload)
        self.assertEqual(self.cable.enables,0)

    def test_failed_backup(self):
        with patch.object(flash,"Link",return_value=self.cable),patch.object(flash,"backup",side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError,"disk full"):
                flash.update("install",self.target[:flash.STREAM_SIZE])
        self.assertEqual(self.cable.enables,0)
        self.assertEqual(self.cable.data,self.old)

    def test_backup_identity_and_corruption(self):
        with tempfile.TemporaryDirectory() as base:
            path=flash.save_backup(self.old,self.cable.jedec,self.cable.serial,Path(base))
            self.assertEqual(flash.load_backup(path,self.cable.serial),self.old)
            with self.assertRaisesRegex(ValueError,"different"):
                flash.load_backup(path,"other")
            with path.open("r+b") as f:
                f.seek(4000)
                f.write(b"bad")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                flash.load_backup(path)

    def test_refused_failed_and_changed(self):
        for issue in ("refusal","bad_erase","bad_program","changed"):
            c=Cable(self.old)
            if issue=="changed":
                c.data[907400]^=1
            else:
                setattr(c,issue,True)
            with self.subTest(issue=issue),self.assertRaises(OSError):
                flash.BootFlash(flash.Tap(c)).replace(self.old,self.target)
            self.assertFalse(c.enabled)
            self.assertFalse(c.reboots)
            self.assertEqual(c.data[flash.WINDOW:],self.old[flash.WINDOW:])

    def test_install_restore(self):
        new=bytearray(self.target[:flash.STREAM_SIZE])
        new[102:105]=b"G16"
        new[45492:45650]=bytes(range(158))
        with redirect_stdout(StringIO()):
            roundtrip(self.old,bytes(new))

    def test_restore_after_interruption_preserves_adjacent_data(self):
        # A power cut during the final sector can leave the current chip
        # unbootable. A trusted earlier backup must still be restorable.
        c=Cable(image(0xd863))
        c.data[:flash.PAGE]=b"\xff"*flash.PAGE
        c.flags=0x4460
        c.code=0
        c.data[flash.STREAM_SIZE:flash.STREAM_SIZE+4]=b"NEW!"
        with tempfile.TemporaryDirectory() as base,patch.object(flash,"Link",return_value=c), \
             patch("time.sleep"),redirect_stdout(StringIO()):
            folder=Path(base)
            saved=flash.save_backup(self.old,c.jedec,c.serial,folder)
            flash.update("restore",self.old[:flash.STREAM_SIZE],backup_file=saved,folder=folder)
        self.assertEqual(c.data[:flash.STREAM_SIZE],self.old[:flash.STREAM_SIZE])
        self.assertEqual(c.data[flash.STREAM_SIZE:flash.STREAM_SIZE+4],b"NEW!")
        self.assertEqual(c.data[flash.STREAM_SIZE+4:],self.old[flash.STREAM_SIZE+4:])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup",type=Path)
    parser.add_argument("--profile",choices=flash.PROFILES,default="tv")
    args=parser.parse_args()
    from tools.station import image as local_disc
    roundtrip(flash.load_backup(args.backup),flash.startup(args.profile),
              local_disc() if args.profile=="station" else None)
