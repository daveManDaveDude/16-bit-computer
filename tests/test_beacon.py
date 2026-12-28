"""Exercise the desktop drive and the v2 input format without a real board."""
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from tools import board, desk, beacon, beacon_test, fpga, tang
from tools.beacon import BLOCK, META, Desktop, Response, recover
from tools.fpga import ROOT, transmitter_reset, verify_data_outputs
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


class UsbTests(unittest.TestCase):
    a=(2,0x04036010,b"deskA",b"USB Debugger A")
    b=(2,0x04036010,b"deskB",b"USB Debugger B")
    hidden=(1,0,b"",b"")

    def test_missing_busy_and_ambiguous_are_distinct(self):
        for devices in ([],[(2,0x04036010,b"otherA",b"Unrelated adapter")]):
            with self.assertRaisesRegex(tang.NotDetected,"different USB port"):
                tang.select_channel(devices,"A")
        for entry in (self.hidden,(3,*self.a[1:])):
            with self.assertRaisesRegex(OSError,"in use"):
                tang.select_channel([entry,self.b],"A")
        other=(2,0x04036010,b"otherA",b"USB Debugger A")
        with self.assertRaisesRegex(OSError,"Connect just one"):
            tang.select_channel([self.a,other],"A")
        self.assertEqual(tang.select_channel([self.a,other],"A","other"),b"otherA")
        # Channel A is already open when the bridge locates B.
        self.assertEqual(tang.select_channel([self.hidden,self.b],"B","desk"),b"deskB")

    def test_usb_detection_waits_for_the_matching_pair_only(self):
        other=(2,0x04036010,b"otherB",b"USB Debugger B")
        with patch.object(tang,"driver") as driver,patch.object(tang,"device_list") as channels, \
                patch.object(tang.time,"sleep") as delay:
            channels.side_effect=[[],[self.a,other],[self.b,self.a]]
            self.assertEqual(tang.usb_pair(),"desk")
            self.assertEqual(delay.call_count,2)
            channels.side_effect=None
            channels.return_value=[self.a,other]
            with patch.object(tang,"failed_usb_ports",return_value=[]), \
                    self.assertRaisesRegex(tang.NotDetected,"Debugger B"):
                tang.usb_pair(timeout=0)
            driver.return_value.FT_OpenEx.assert_not_called()

    def test_input_channel_can_be_used_without_the_programmer(self):
        other=(2,0x04036010,b"otherB",b"USB Debugger B")
        with patch.object(tang,"driver") as driver,patch.object(tang,"device_list") as channels:
            for devices in ([self.b],[self.hidden,self.b],[(3,*self.a[1:]),self.b]):
                channels.return_value=devices
                self.assertEqual(tang.usb_uart(timeout=0),"desk")
            channels.return_value=[self.b,other]
            with self.assertRaisesRegex(OSError,"Connect just one"):
                tang.usb_uart(timeout=0)
            self.assertEqual(tang.usb_uart("other",timeout=0),"other")
            channels.return_value=[self.a,(3,*self.b[1:])]
            with self.assertRaisesRegex(OSError,"in use"):
                tang.usb_uart(timeout=0)
            driver.return_value.FT_OpenEx.assert_not_called()

    def test_input_launcher_mounts_beacon_without_reloading_sram(self):
        for args,folder,check in (([],beacon.DEFAULT,False),(["--folder","Projects"],"Projects",False),
                                  (["--check"],beacon.DEFAULT,True)):
            with self.subTest(args=args),patch("sys.argv",["desk",*args]), \
                    patch.object(desk,"usb_uart",return_value="paired") as pair, \
                    patch("dock.controls.attach",return_value=False), \
                    patch.object(desk,"connect") as connect,patch.object(beacon,"control") as control:
                probe=connect.return_value.__enter__.return_value
                probe.ask.return_value=[0]*5+[0x4702,0x534c]
                desk.main()
                pair.assert_called_once_with(None)
                connect.assert_called_once_with("paired",wait_startup=True)
                control.assert_called_once_with("paired",folder,check=check)

    def test_input_launcher_rejects_busy_usb_before_probing(self):
        with patch("sys.argv",["desk"]),patch.object(desk,"connect") as connect, \
                patch.object(desk,"usb_uart",side_effect=OSError("Debugger B in use")):
            with self.assertRaisesRegex(SystemExit,"Debugger B in use"):
                desk.main()
            connect.assert_not_called()

    def test_wait_for_configuration_does_not_program_the_board(self):
        with patch.object(board,"Link"),patch.object(board,"Tap") as factory:
            tap=factory.return_value
            tap.user.return_value=0x4716<<112
            with board.connect("paired",wait_startup=True):
                tap.wait_status.assert_called_once_with(0x208f,0x2000,timeout=10,interval=.1)
                tap.select_user.assert_called_once_with()
            tap.wait_status.side_effect=OSError("Configuration timeout")
            with self.assertRaisesRegex(OSError,"Configuration timeout"):
                with board.connect("paired",wait_startup=True):
                    self.fail("The debug interface isn't ready")
            tap.select_user.assert_called_once_with()
            tap.load.assert_not_called()

    def test_windows_problem_requires_a_matching_port(self):
        old="Port_#0012.Hub_#0001"
        failed="Port_#0013.Hub_#0001"
        windows=SimpleNamespace(name="nt",environ={"SystemRoot":"Windows"})
        with patch.object(tang,"os",windows),patch.object(subprocess,"run") as run, \
                patch.object(tang,"driver") as driver,patch.object(tang,"device_list",return_value=[]):
            run.return_value=SimpleNamespace(returncode=0,stdout=f"FTDI {old}\nERROR {failed}\n")
            self.assertEqual(tang.failed_usb_ports(),[])
            run.return_value.stdout+=f"FTDI {failed}\nERROR unknown\n"
            with self.assertRaisesRegex(tang.NotDetected,"Code 43.*0013"):
                tang.usb_pair(timeout=0)
            driver.return_value.FT_OpenEx.assert_not_called()
            run.return_value.returncode=1
            self.assertEqual(tang.failed_usb_ports(),[])
            for failure in (OSError(),subprocess.TimeoutExpired("powershell",6)):
                run.side_effect=failure
                with self.assertRaisesRegex(tang.NotDetected,"Debugger A"):
                    tang.usb_pair(timeout=0)

    def test_no_upload_or_file_creation_if_input_is_busy(self):
        with patch.object(tang,"driver"),patch.object(tang,"device_list",return_value=[self.a,self.hidden]), \
                patch.object(beacon,"connect") as connect,patch.object(beacon,"Volume") as disk:
            with self.assertRaisesRegex(OSError,"Debugger B unavailable"):
                beacon.control(load=True)
            connect.assert_not_called()
            disk.assert_not_called()

    def test_idle_link_and_prompt_disc_confirmation(self):
        empty=Response(bytes(64),0x0201,0,0,0,0,0,0x0500,0x4243)
        request=replace(empty,job=0x11,ticket=7)
        host=object.__new__(Desktop)
        with patch.object(host,"exchange",return_value=empty) as exchange, \
                patch.object(host,"document",return_value=Document("A.gl","ok")):
            host.__init__(None)
            host.disk=SimpleNamespace(save=lambda i,d:saved.append((i,d)))
            host.last_settings=0
            host.settings_delay=0
            saved=[]
            exchange.reset_mock()
            for ms in range(0,3000,10):
                host.service(ms/1000)
            self.assertEqual(exchange.call_count,4)
            self.assertTrue(all(c.args[0]==0xb201 for c in exchange.call_args_list))
            exchange.return_value=request
            host.service(3)
            self.assertEqual(saved,[])
            host.service(3.05)
            self.assertEqual(saved,[(0,Document("A.gl","ok"))])
            exchange.assert_called_with(0xb202,7,0x600d)


class ClockTests(unittest.TestCase):
    def test_synthesis_scratch_paths(self):
        with patch.object(fpga,"os",SimpleNamespace(name="posix")), \
                patch.object(fpga.tempfile,"gettempdir",return_value="scratch") as temp:
            self.assertEqual(fpga.synthesis_directory(Path("build")),"build")
            for name in ("Beacon Desktop","folder#1","folder\t2"):
                self.assertEqual(fpga.synthesis_directory(Path(name)),"scratch")
            temp.return_value="another unsafe path"
            with self.assertRaisesRegex(OSError,"TEMP"):
                fpga.synthesis_directory(Path("#abc"))

    def test_fast_clock_only_replaces_known_feeder(self):
        from scripts.beacon_hdmi import INDIRECT, DIRECT, tree, direct_clock, verify_fast
        def route(spec):
            return ";".join(f"{wire};{pip};5" for wire,pip in tree(spec).items())
        attrs={"ROUTING":route(INDIRECT)}
        pixel={"ROUTING":"unchanged"}
        module={"netnames":{"fast":{"attributes":attrs},"clk":{"attributes":pixel}}}
        with self.assertRaisesRegex(RuntimeError,"direct HDMI"):
            verify_fast(module)
        direct_clock(module)
        verify_fast(module)
        self.assertEqual(pixel,{"ROUTING":"unchanged"})
        self.assertEqual(attrs["ROUTING"],route(DIRECT))
        direct_clock(module)
        self.assertEqual(attrs["ROUTING"],route(DIRECT))
        # Do not accept another PLL, a missing output or a duplicate driver.
        for bad in (route(INDIRECT).replace("BRPLL0CLK0","BLPLL0CLK0"),
                    route(DIRECT).replace("X29Y54/FCLKA","X30Y54/FCLKA"),
                    route(INDIRECT).rsplit(";",3)[0],
                    route(INDIRECT)+";X53Y45/F4;;5",route(INDIRECT)+";"):
            attrs["ROUTING"]=bad
            with self.assertRaises(RuntimeError):
                direct_clock(module)
            self.assertEqual(attrs["ROUTING"],bad)
            with self.assertRaises(RuntimeError):
                verify_fast(module)

    def test_clock_tree_checks_the_device_database(self):
        from scripts.beacon_hdmi import check_device, PLL_OUT, INDIRECT, DIRECT, tree
        switches={pip:wire for source in (INDIRECT,DIRECT)
                  for wire,pip in tree(source).items() if pip}
        chip=SimpleNamespace(getBelPinWire=lambda bel,pin:PLL_OUT,
                             getPipSrcWire=lambda pip:PLL_OUT,
                             getPipDstWire=switches.get)
        check_device(chip)
        switches.pop("X28Y54/HCLK_IN2/BRPLL0CLK0")
        with self.assertRaisesRegex(RuntimeError,"clock connection"):
            check_device(chip)

    def test_missing_data_segment(self):
        from scripts.beacon_hdmi import connections
        nets={}
        cells={f"hdmi.lane[{i}].ser":{"connections":{}} for i in range(3)}
        for lane,bit,site,path in connections():
            pin=[10*lane+bit]
            cells[f"hdmi.lane[{lane}].ser"]["connections"][f"D{bit}"]=pin
            route=site.replace("/DFF","/Q")+";;6"+"".join(f";wire;{pip};6" for pip in path)
            nets[f"hdmi.lane[{lane}].bits[{bit}]"]={"bits":pin,"attributes":{"ROUTING":route}}
        module={"cells":cells,"netnames":nets}
        verify_data_outputs(module)
        attrs=nets["hdmi.lane[2].bits[7]"]["attributes"]
        attrs["ROUTING"]=attrs["ROUTING"].rsplit(";",3)[0]
        with self.assertRaisesRegex(RuntimeError,"lane 2 data bit 7"):
            verify_data_outputs(module)

    def test_four_lanes_and_shared_reset(self):
        nets={"clk":{"bits":[2]},"fast":{"bits":[3]}}
        cells={str(i):{"type":"OSER10","connections":{"RESET":[1],"PCLK":[2],"FCLK":[3]}}
               for i in range(4)}
        cells["reg"]={"type":"DFFNS","connections":{"Q":[1]}}
        module={"cells":cells,"netnames":nets}
        self.assertIs(transmitter_reset(module),cells["reg"])
        for port in ("RESET","PCLK","FCLK"):
            with patch.dict(cells["3"]["connections"],{port:[99]}),self.assertRaises(RuntimeError):
                transmitter_reset(module)
        with patch.dict(cells,{"extra":cells["reg"]}),self.assertRaises(RuntimeError):
            transmitter_reset(module)
        del cells["0"]
        with self.assertRaises(RuntimeError):
            transmitter_reset(module)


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
        with TemporaryDirectory() as tmp,patch("tools.beacon.connect",return_value=nullcontext(MagicMock())), \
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
