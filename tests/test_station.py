"""Local system disc and input-only connection. No USB or real flash operations."""
from contextlib import nullcontext,redirect_stdout
from io import StringIO
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch,MagicMock

from tools import beacon,desk,flash,station
from tools.volume import Document,Volume
from .test_flash import Cable,image


class MediaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disc=station.image()

    def test_layout(self):
        self.assertEqual(station.crc(b"123456789"),0x0376e6e7)
        station.check_image(self.disc)
        words=station.unpack(self.disc[:station.SIZE])
        self.assertEqual(len(words),0x30000)
        for _,base,part in station.system_words():
            self.assertEqual(words[base:base+len(part)],part)
        for i,(name,text) in enumerate(station.examples().items()):
            start=0x20000+i*8192
            self.assertEqual(Document.decode(words[start:start+8192]),Document(name,text))
        self.assertFalse(any(words[0x28000:]))
        for address in (0,0x30000,station.SIZE,station.SIZE+4,station.SIZE+10):
            bad=bytearray(self.disc)
            bad[address]^=1
            with self.assertRaises(ValueError):
                station.check_image(bad)

    def test_install_boundaries_and_occupied_media(self):
        for pos in (station.END-1,station.BASE,station.FILES+11,station.FILES_END-1):
            old=bytearray(image(0x650b))
            old[pos]=97
            cable=Cable(old)
            chip=flash.SystemFlash(flash.Tap(cable))
            chip.begin()
            with self.assertRaises(ValueError):
                chip.stage(bytes(old),self.disc)
            self.assertEqual(cable.enables,0)
        for p in (0,flash.WINDOW,station.BASE-256,station.BASE+1,station.END,station.FILES):
            with self.assertRaises(ValueError):
                chip._program(p,bytes(256))
        with self.assertRaises(ValueError):
            chip._program(station.BASE,None)
        self.assertEqual(cable.enables,0)

    def test_install_and_boot_only_rollback(self):
        # A configuration restore must preserve the system disc and local saves.
        old=image(0x650b)
        # Change both the data next to the sync header and the final sector.
        boot=bytearray(image(0x55d9)[:flash.STREAM_SIZE])
        boot[120:124]=b"DISC"
        boot=bytes(boot)
        cable=Cable(old)
        cable.allow_disc=True
        with TemporaryDirectory() as base,patch.object(flash,"Link",return_value=cable), \
             patch.object(flash,"startup",return_value=boot),patch("time.sleep"),redirect_stdout(StringIO()):
            folder=Path(base)
            flash.update("install",boot,folder=folder,disc=self.disc)
            self.assertEqual(cable.code,0x55d9)
            self.assertEqual(cable.data[station.BASE:station.END],self.disc)
            backup,=folder.glob("*/startup.bin")
            self.assertEqual(flash.load_backup(backup,"virtual"),old)
            self.assertTrue(all(op==2 for op,addr in cable.writes if addr>=flash.WINDOW))
            self.assertEqual(cable.writes[-1],(2,0))
            cable.data[station.FILES+1]=91
            extra=bytes(cable.data[flash.STREAM_SIZE:])
            count=len(cable.writes)
            flash.update("install",boot,folder=folder,disc=self.disc)
            self.assertEqual(count,len(cable.writes))
            flash.update("restore",old[:flash.STREAM_SIZE],folder=folder,backup_file=backup)
            self.assertEqual(cable.data,old[:flash.STREAM_SIZE]+extra)

    def test_prepare_resumes_only_complete_pages_and_commits_last(self):
        # A power cut between pages leaves an exact prefix. A torn byte
        # inside a page must stop the retry before sending write-enable.
        raw=bytearray(image(0x650b))
        cut=station.BASE+station.SIZE-2*flash.PAGE
        raw[station.BASE:cut]=self.disc[:cut-station.BASE]
        raw[cut+5]=self.disc[cut-station.BASE+5]^1
        c=Cable(raw)
        c.allow_disc=True
        chip=flash.SystemFlash(flash.Tap(c))
        chip.begin()
        with self.assertRaisesRegex(ValueError,"Nonblank"):
            chip.stage(bytes(raw),self.disc)
        self.assertEqual(c.enables,0)
        raw[cut+5]=255
        c=Cable(raw)
        c.allow_disc=True
        with TemporaryDirectory() as base,patch.object(flash,"Link",return_value=c), \
             patch("time.sleep"),redirect_stdout(StringIO()):
            flash.update("prepare",None,folder=Path(base),disc=self.disc)
            saved,=Path(base).glob("*/startup.bin")
            self.assertEqual(flash.load_backup(saved,c.serial),raw)
        self.assertEqual(c.writes,[(2,cut),(2,cut+flash.PAGE),(2,station.BASE+station.SIZE)])
        self.assertEqual((c.code,c.reboots),(0x650b,1))
        self.assertEqual(c.data,raw[:station.BASE]+self.disc+raw[station.END:])

    def test_recovery_is_independent_of_boot_stream(self):
        raw=bytearray(image(0x650b))
        raw[station.BASE:station.END]=self.disc
        raw[:flash.SECTOR]=b"\xff"*flash.SECTOR
        with TemporaryDirectory() as base,redirect_stdout(StringIO()):
            dump=flash.save_backup(raw,flash.NOR_ID,"virtual",Path(base))
            with self.assertRaisesRegex(ValueError,"boot image"):
                flash.load_backup(dump)
            docs,settings=station.from_backup(dump)
            self.assertEqual(docs,[Document(k,v) for k,v in station.examples().items()])
            self.assertEqual(settings,0)
            with dump.open("r+b") as handle:
                handle.seek(station.BASE+128)
                handle.write(b"bad")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                station.from_backup(dump)
            raw[station.BASE+128]^=1
            damaged=flash.save_backup(raw,flash.NOR_ID,"virtual",Path(base))
            with self.assertRaisesRegex(ValueError,"damaged|Damaged"):
                station.from_backup(damaged)

    def test_restore_records_and_export(self):
        raw=bytearray(image(0x650b))
        raw[station.BASE:station.END]=self.disc
        def put(slot,side,version,doc):
            pos=station.FILES+(slot<<16)+(side<<15)
            if slot:
                words=doc.encode()
                words.extend([0]*(8192-len(words)))
                data=b"".join(struct.pack(">HH",hi,lo) for lo,hi in zip(words[::2],words[1::2]))
                raw[pos+4096:pos+20480]=data
                value=station.crc(data)
            else:
                value=doc
            raw[pos:pos+16]=struct.pack(">IHHII",station.FILE_MAGIC+slot,65535-version,version,value,value^0xffffffff)
            return pos
        put(0,0,1,33)
        old=Document("Sum.gl","before\n")
        new=Document("Sum.gl","after\n")
        a=put(2,0,65535,old)
        b=put(2,1,0,new)
        self.assertEqual(station.record(raw,2),(0,1,new))
        with TemporaryDirectory() as base,redirect_stdout(StringIO()):
            folder=Path(base)
            source=flash.save_backup(raw,flash.NOR_ID,"example",folder)
            files,settings=station.from_backup(source)
            self.assertEqual((files[1],settings,len(files)),(new,33,4))
            p1=station.export(files,settings,folder)
            p2=station.export(files,settings,folder)
            self.assertNotEqual(p1,p2)
            self.assertEqual(Volume(p1).documents,files)
            self.assertEqual(Volume(p1).settings,33)
            with self.assertRaises(ValueError):
                station.export([old,new],settings,folder)
        raw[b+4100]^=1
        self.assertEqual(station.record(raw,2),(65535,0,old))
        raw[a+4101]^=1
        with self.assertRaisesRegex(ValueError,"No intact"):
            station.record(raw,2)

    def test_preview_and_cancel_no_usb(self):
        with patch.object(flash,"Link",side_effect=AssertionError("USB")),patch.object(flash,"update") as update, \
             patch.object(flash,"startup",return_value=image(0x55d9)[:flash.STREAM_SIZE]),redirect_stdout(StringIO()):
            for answer in ("","FLASH 650B","FLASH D863"):
                with patch("builtins.input",return_value=answer):
                    flash.main(["--install","station"])
                    flash.main(["--prepare-station"])
            update.assert_not_called()
            with patch("builtins.input",return_value="FLASH 55D9"):
                flash.main(["--install","station"])
            self.assertEqual(update.call_args.kwargs["disc"],self.disc)


class LocalInputTests(TestCase):
    def test_export_requires_two_equal_reads_and_stable_end(self):
        state=SimpleNamespace(local=True,mounted=True,status=2,options=32,ticket=9)
        files=[Document("First.gl","one"),Document("Second.gl","two")]+[None]*6
        with patch("tools.board.connect") as conn,patch.object(beacon,"Desktop") as desktop:
            conn.return_value.__enter__.return_value.ask.return_value=[0]*5+[0x4703,0x534c]
            d=desktop.return_value
            d.document.side_effect=files*2
            d.check.return_value=state
            self.assertEqual(station.snapshot(),(files[:2],32))
            d.document.side_effect=files+[Document("First.gl","three")]+files[1:]
            with self.assertRaisesRegex(OSError,"changed"):
                station.snapshot()
            for fields in (dict(status=1),dict(ticket=10),dict(mounted=False),dict(options=0)):
                d.document.side_effect=files*2
                d.check.side_effect=[state,state,SimpleNamespace(**(vars(state)|fields))]
                with self.assertRaisesRegex(OSError,"changed"):
                    station.snapshot()
            d.service.assert_not_called()
            d.mount.assert_not_called()

    def test_launcher_uses_only_uart_and_releases_a(self):
        board=MagicMock()
        board.ask.return_value=[0]*5+[0x4703,0x534c]
        uart=MagicMock()
        with patch("sys.argv",["desk"]),patch.object(desk,"usb_uart",return_value="T"), \
             patch("dock.controls.attach",return_value=False), \
             patch.object(desk,"connect") as conn,patch.object(desk,"Link",return_value=nullcontext(uart)) as link, \
             patch.object(beacon,"Desktop") as host,patch.object(beacon,"check_uart") as check, \
             patch.object(beacon,"Volume",side_effect=AssertionError("PC disc")), \
             patch.object(desk,"window") as window,redirect_stdout(StringIO()):
            conn.return_value.__enter__.return_value=board
            window.side_effect=lambda *a,**kw:self.assertEqual(conn.return_value.__exit__.call_count,2)
            host.return_value.check.return_value.mounted=True
            desk.main()
            link.assert_called_once_with("B","T")
            window.assert_called_once_with(uart,local=True)
            check.assert_called_once_with(board,uart,0x4703)
            host.return_value.mount.assert_not_called()
            host.return_value.service.assert_not_called()
            uart.write.assert_called_once_with(desk.report_hd())
            with patch("sys.argv",["desk","--folder","Project"]),self.assertRaisesRegex(SystemExit,"saves on the Tang"):
                desk.main()

    def test_media_fault_never_starts_input(self):
        with patch.object(desk,"connect"),patch.object(desk,"Link"),patch.object(beacon,"Desktop") as host, \
             patch.object(desk,"window") as window:
            state=host.return_value.check.return_value
            state.mounted=False
            state.job=61<<10
            with self.assertRaisesRegex(OSError,"damaged"):
                desk.local_input("T")
            window.assert_not_called()

    def test_pc_mount_does_not_run_on_local_media(self):
        with patch.object(beacon,"connect"),patch.object(beacon,"Desktop") as host, \
             patch.object(beacon,"Volume") as volume:
            host.return_value.message.local=True
            with self.assertRaisesRegex(OSError,"local flash"):
                beacon.control()
            volume.assert_not_called()
            host.return_value.mount.assert_not_called()
