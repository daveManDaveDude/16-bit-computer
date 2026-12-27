"""Exercise the desktop drive and the v2 input format without a real board."""
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import desk, beacon_test
from tools.beacon import BLOCK, META, Desktop, Response, recover
from tools.fpga import ROOT
from genesis.glimmer import compile_file
from tools.board import word_hash
from tools.volume import Document, MAX_TEXT, Volume
from .test_desk import Sink, checksum


def unpack(report):
    assert report[0]==report[-1]==192
    payload=report[1:-1].replace(b"\xdb\xdc",b"\xc0").replace(b"\xdb\xdd",b"\xdb")
    assert len(payload)==7 and checksum(payload)==0
    tag,common,game,char,lo,mix,_=payload
    assert tag&224==96
    x=lo|((mix&7)<<8)
    y=(mix>>3)|((tag&31)<<5)
    return common,game,char,None if (x,y)==(2047,1023) else (x,y)


class DriveTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"Beacon Files"

    def test_roundtrip_limits(self):
        for doc in [Document("a.txt",""),Document("1234567890123456789.GL","~~~\n"),
                    Document("Z.gl"," "*MAX_TEXT), Document("t.txt","\n"*511)]:
            self.assertEqual(doc,Document.decode(doc.encode()))
        for name in ("",".gl","x.gl.bat","C:\\x.gl","Lpt0.gl","nUL.txt","../q.gl","A/B.gl",
                     "u v.gl","a.b.gl","a"*20+".gl","x.gl\n","con.TXT","badØ.gl"):
            with self.assertRaises(ValueError,msg=name):
                Document(name,"")
        for body in ("x"*8160,"\n"*512,"\x7f","\t","A\0b","é"):
            with self.assertRaises(ValueError):
                Document("Bad.gl",body)
        raw=Document("Short.txt","X").encode()
        for data in ([],raw[:32],raw[:-1]+[12],[0]+raw[1:],raw[:1]+[97]*24+raw[25:],
                     raw[:32]+[256,0]):
            with self.assertRaises(ValueError):
                Document.decode(data)

    def test_create_edit_and_reconnect(self):
        disk=Volume(self.path)
        self.assertEqual([d.name for d in disk.documents],["Flight.gl","Sum.gl","drift.gl","Notes.txt"])
        new=Document("Chip.gl","proc main()\n  out(2055)\nend\n")
        disk.save(4,new)
        disk.save(4,replace(new,body="xyz"))
        self.assertEqual((self.path/"Chip.gl").read_bytes(),b"xyz")
        for flags in (1,2,4,8,16,32,62,0):
            disk.preferences(flags)
            other=Volume(self.path)
            self.assertEqual(other.settings,flags)
            self.assertEqual(other.documents,disk.documents)
        for flags in (-1,3,63,64):
            with self.assertRaises(ValueError):
                disk.preferences(flags)
        for index,doc in ((4,Document("Different.gl","")),(-1,new),(8,new),
                          (6,new),(5,Document("chip.GL",""))):
            with self.assertRaises(ValueError):
                disk.save(index,doc)
        self.assertEqual((self.path/"Chip.gl").read_bytes(),b"xyz")

    def test_external_changes_win(self):
        self.path.mkdir()
        first=self.path/"Example.gl"
        first.write_bytes(b"# mixed\r\n# ending\r")
        disk=Volume(self.path)
        self.assertEqual(disk.documents,[Document(first.name,"# mixed\n# ending\n")])
        first.write_bytes(b"x"*18)
        extra=self.path/"New.gl"
        extra.write_bytes(b"unrelated")
        for name,slot in ((first,0),(extra,1)):
            with self.assertRaises(OSError):
                disk.save(slot,Document(name.name,"editor"))
        self.assertEqual(first.read_bytes(),b"x"*18)
        self.assertEqual(extra.read_bytes(),b"unrelated")
        self.assertEqual(set(self.path.iterdir()),{first,extra})

    def test_unrelated_files_and_too_many(self):
        self.path.mkdir()
        other=self.path/"pc.dat"
        other.write_bytes(b"other data")
        disk=Volume(self.path)
        self.assertEqual(disk.documents,[])
        for i in range(8):
            disk.save(i,Document(f"Doc{i}.txt",str(i)))
        self.assertEqual(disk.documents,Volume(self.path).documents)
        (self.path/"Last.gl").touch()
        with self.assertRaises(ValueError):
            Volume(self.path)
        self.assertEqual(other.read_bytes(),b"other data")

    def test_link_does_not_write_through(self):
        path=self.root/"outside.txt"
        path.write_text("external")
        disk=Volume(self.path)
        try:
            (self.path/"link.txt").symlink_to(path)
        except OSError:
            # Some Windows accounts cannot create a symlink. Simulate the
            # reparse-point result and still exercise both refusals.
            (self.path/"link.txt").touch()
            guard=patch("tools.volume.linked",side_effect=lambda p:p.name=="link.txt")
            guard.start()
            self.addCleanup(guard.stop)
        with self.assertRaises((ValueError,OSError)):
            disk.save(4,Document("link.txt","changed"))
        with self.assertRaises((ValueError,OSError)):
            Volume(self.path)
        self.assertEqual(path.read_text(),"external")


class BenchTests(unittest.TestCase):
    def test_invalid_setup_never_reloads_sram(self):
        with patch.object(beacon_test,"control") as control, patch.object(beacon_test,"connect") as connect, \
                patch.object(beacon_test,"check_board"),patch.object(beacon_test,"check_media"), \
                patch.object(beacon_test.subprocess,"run",side_effect=OSError("Node unavailable")):
            with self.assertRaisesRegex(OSError,"Node unavailable"):
                beacon_test.exercise(restore="default")
            control.assert_not_called()
            connect.assert_not_called()
        from tools import beacon
        with patch.object(beacon,"connect") as connect:
            for opts in (dict(mount=True),dict(load=True)):
                with self.assertRaises(ValueError):
                    beacon.control(check=True,**opts)
            connect.assert_not_called()

    def test_failed_uart_restores_only_after_loading(self):
        with TemporaryDirectory() as folder, patch.object(beacon_test,"control") as control, \
                patch.object(beacon_test,"check_board"),patch.object(beacon_test,"check_media"), \
                patch.object(beacon_test,"connect") as connect,patch.object(beacon_test.subprocess,"run"), \
                patch.object(beacon_test,"Link",side_effect=OSError("No UART")):
            connect.side_effect=OSError("Board busy")
            with self.assertRaisesRegex(OSError,"Board busy"):
                beacon_test.exercise(restore=folder)
            control.assert_not_called()
            connect.side_effect=None
            with self.assertRaisesRegex(OSError,"No UART"):
                beacon_test.exercise(restore=folder)
            connect.return_value.__exit__.assert_called_once()
            control.assert_called_once_with(None,folder,load=True,mount=True)


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program=compile_file(ROOT/"desktop/main.gl")

    def session(self,body,caret,mode):
        client=object.__new__(Desktop)
        status=SimpleNamespace(mounted=True,mode=mode)
        client.check=lambda:status
        client.wait=lambda test,timeout:status
        ram=[0]*0x32000
        local=[0]*4096
        ram[:16384]=self.program.image.padded()
        for key,value in dict(warm=1,mounted=1,length=len(body),caret=caret).items():
            local[self.program.symbols[key][0]]=value
        if mode:
            ram[0x4000:0x5000]=local
            local=[0]*4096
        ram[0x30000:0x30000+caret]=body[:caret].encode("ascii")
        ram[0x32000-(len(body)-caret):0x32000]=body[caret:].encode("ascii")
        client.board=SimpleNamespace(read=local.__getitem__)
        client.read=lambda base,n:ram[base:base+n]
        return client,ram,status

    def test_rescue_live_and_suspended(self):
        with patch("tools.beacon.compile_file",return_value=self.program):
            for body,caret,mode in (("",0,0),("abc\ndef",3,0),("sample",0,1),
                                    ("Z"*8159,6400,2),("tail\n",5,3)):
                client,ram,_=self.session(body,caret,mode)
                before=ram.copy()
                self.assertEqual(client.editor_copy().body,body)
                self.assertEqual(before,ram)
            client,ram,state=self.session("No change",2,0)
            state.mounted=False
            with self.assertRaises(OSError):
                client.editor_copy()
            state.mounted=True
            ram[111]^=1
            with self.assertRaises(OSError):
                client.editor_copy()
            ram[111]^=1
            read=client.read
            def changing(base,n):
                if base==0x30000:
                    ram[base]^=1
                return read(base,n)
            client.read=changing
            with self.assertRaises(OSError):
                client.editor_copy()

    def test_recovery_never_replaces_an_existing_file(self):
        with TemporaryDirectory() as tmp,patch("tools.beacon.connect",return_value=nullcontext(None)), \
                patch("tools.beacon.Desktop") as desk_client,patch("tools.beacon.time.strftime",return_value="test"):
            folder=Path(tmp)
            old=folder/"test.txt"
            old.write_bytes(b"older")
            desk_client.return_value.editor_copy.return_value=Document("Copy.txt","New text\n")
            first=recover(folder=folder)
            second=recover(folder=folder)
            self.assertNotEqual(first,second)
            self.assertEqual(old.read_bytes(),b"older")
            self.assertEqual(first.read_bytes(),b"New text\n")
            self.assertEqual(second.read_bytes(),first.read_bytes())


class InputTests(unittest.TestCase):
    def test_hd_boundaries_and_escapes(self):
        for y in (0,1,31,32,511,512,719):
            for x in range(1280):
                args=128,4,192 if x&1 else 219,(x,y)
                self.assertEqual(unpack(desk.report_hd(*args)),args)
        for x in (0,1279):
            for y in range(720):
                self.assertEqual(unpack(desk.report_hd(point=(x,y)))[-1],(x,y))
        for args in ((128,),(64,),(0,64),(0,0,256),(0,0,0,(1280,0)),(0,0,0,(0,720))):
            with self.assertRaises(ValueError):
                desk.report_hd(*args)
        self.assertEqual(unpack(desk.report_hd()),(0,0,0,None))
        self.assertEqual(desk.locate(1279,719,1280,720,True),(1279,719))
        self.assertEqual(desk.locate(800,600,1600,1200,True),(640,360))
        self.assertIsNone(desk.locate(800,10,1600,1200,True))

    def test_mixed_case_shift_ctrl_and_returns(self):
        sink=Sink()
        pad=desk.Inputs(sink,True)
        pad.point=(920,451)
        for i,(key,text,control,shift,expected) in enumerate([
                ("a","a",False,False,(1,97)),("A","A",False,True,(1,193)),
                ("Left","",False,True,(1,129)),("n","",True,False,(0,14)),
                ("z","",True,True,(0,149)),("F2","",False,False,(0,25)),
                ("F5","",False,False,(0,12)),("F8","",False,False,(0,31)),
                ("F12","",False,False,(0,31)),("e","e",False,False,(0,101)),
                ("F3","",False,True,(0,156)),("f","",True,False,(0,10)),
                ("g","",True,False,(0,29)),("s","",True,False,(0,19)),("Escape","",False,False,(32,27))]):
            pad.press(key,text,control,shift)
            pad.release(key)
            pad.poll(1+i*.1)
            self.assertEqual(unpack(sink.sent[-1]),(0,*expected,(920,451)))
        pad.press("mouse1")
        pad.release("mouse1")
        pad.point=(0,0)
        pad.poll(3)
        self.assertEqual(unpack(sink.sent[-1]),(128,0,0,(920,451)))
        pad.poll(3.035)
        self.assertEqual(unpack(sink.sent[-1]),(0,0,0,(920,451)))
        pad.poll(3.065)
        self.assertEqual(unpack(sink.sent[-1]),(0,0,0,(0,0)))
        pad.press("a","a")
        pad.press("F12")
        pad.poll(4)
        self.assertEqual(unpack(sink.sent[-1])[2],31)
        pad.clear()
        self.assertEqual(sink.sent[-1],desk.report_hd())

    def test_hd_double_click_and_repeat(self):
        sink=Sink()
        pad=desk.Inputs(sink,True)
        for point in ((72,190),(477,259)):
            pad.point=point
            pad.press("mouse1")
            pad.point=(point[0]+10,point[1])
            pad.release("mouse1")
        for i in range(4):
            pad.poll(5+i*.030)
            pad.poll(5+i*.030+.010)
        self.assertEqual([unpack(p)[::3] for p in sink.sent[1:]],[
            (128,(72,190)),(0,(82,190)),(128,(477,259)),(0,(487,259))])
        for _ in range(5):
            pad.press("F5")
        pad.release("F5")
        pad.press("F5")
        self.assertEqual(list(pad.text),[12,12])
        pad.clear()
        pad.poll(6)
        self.assertEqual(sink.sent[-1],desk.report_hd())

    def test_probe_signature_width_and_regions(self):
        data=BLOCK.pack(*range(32))
        header=META.pack(0x0201,word_hash(range(32)),35,4,0x0115,6,0xd53e,0x4243)
        response=Response.unpack((int.from_bytes(data+header,"little")<<128)|(0x4716<<112))
        self.assertTrue(response.mounted and response.ready)
        self.assertFalse(response.busy or response.failed)
        self.assertEqual((response.status,response.mode,response.options),(1,2,62))
        self.assertEqual(response.block,data)
        for invalid in (0xffff,0x4716<<112):
            with self.assertRaises(OSError):
                Response.unpack(invalid)
        client=object.__new__(Desktop)
        for address in (-1,3,0x4000,0x14000,0x30000,0x280000,0x400000):
            with self.assertRaises(ValueError):
                client.block(address,data)
