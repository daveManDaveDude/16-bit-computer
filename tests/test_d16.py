"""Offline checks for the cartridge. No attached Tang or game data needed."""
import os
import zlib
from contextlib import nullcontext,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,call,patch

from d16.assets import Wad,locate
from d16.board import Console,Status,packet,message,report,safe_to_start
from d16.build import Cartridge
from d16.controls import Pad
from d16.play import play
from d16.web import recording
from genesis.glimmer import Parser,lex
from genesis.machine import Machine


class CartridgeTests(TestCase):
    def test_checkpoint_machine_code(self):
        source="proc main()\n store_ram()\n restore_ram()\nend\n"
        ast=Parser(lex(source,"test.gl")).parse()
        program=Cartridge(SimpleNamespace(pics={},samples={},flats={})).compile(ast)
        cpu=Machine(program.image)
        original=[(0x87ce+i*29317)&65535 for i in range(4096)]
        cpu.ram[:]=original
        written=[]
        read=0
        while not cpu.halted and cpu.steps<100000:
            op=cpu.rom[cpu.pc]
            if op==14:
                written.append(cpu.a)
            if op==33:
                if not read:
                    cpu.ram[:]=[0]*4096
                cpu.input=written[read]
                read+=1
            cpu.step()
        self.assertTrue(cpu.halted)
        self.assertEqual((read,cpu.sp,cpu.rp),(4096,0,0))
        self.assertEqual(written,original)
        self.assertEqual(cpu.ram,original)

    def test_projection_roms_from_empty_build(self):
        from d16.rtl import tables
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/"build"/"d16"
            with patch("d16.rtl.WORK",folder):
                tables()
                def read(name):
                    return [int(row,16) for row in (folder/name).read_text().splitlines()]
                view=read("horizon.hex")
                floor=read("reciprocal.hex")
                self.assertEqual((len(view),len(floor)),(512,256))
                self.assertTrue(all((a+b)%512==0 for a,b in zip(view[:320],view[319::-1])))
                self.assertEqual(floor[:148],floor[147::-1])
                self.assertEqual(floor[73],81920)
                self.assertFalse(any(view[320:]+floor[148:]))
                tables()
                self.assertEqual((view,floor),(read("horizon.hex"),read("reciprocal.hex")))

    def test_usb_frame(self):
        self.assertEqual(report(0xdbc0,-64,9,4),bytes.fromhex("c0d6dbdcdbdddbdc0904c6c0"))
        self.assertEqual(report(),bytes.fromhex("c0d60000000000f2c0"))
        for fields in [(-1,), (65536,), (1,128), (1,-129), (1,1,10), (0,0,0,5)]:
            with self.assertRaises(ValueError):
                report(*fields)

    def test_pad_taps_held_motion_and_release(self):
        p=Pad()
        p.press("W")
        p.press("mouse1")
        p.release("mouse1")
        p.press("F6")
        p.press("4")
        p.turn=-140
        self.assertEqual(p.poll(),report(1|64|(4<<9),-127,command=1))
        p.press("f6")
        self.assertEqual(p.poll(),report(1,-13))
        self.assertEqual(p.poll(),report(1))
        p.turn=15
        self.assertEqual(p.clear(),report())
        self.assertEqual(p.poll(),report())

    def test_debug_frame(self):
        data=bytes(range(32))
        wire=packet(data)
        self.assertEqual(len(wire),54)
        self.assertEqual(wire[:6],b"\x4b\x02\x01\x19\x26\x00")
        payload=int.from_bytes(wire[6:45]+wire[47:48],"little")
        self.assertEqual(payload,message(0xd102,int.from_bytes(data,"little")))
        for n in (0,31,33):
            with self.assertRaises(ValueError):
                packet(bytes(n))
        status=(0x16aa<<304)|(0xccc<<288)|(0x1234567<<160)|(0x4716d016<<96)|(38<<21)|12
        s=Status.decode(status)
        self.assertTrue(s.online and s.running and s.healthy and not s.busy)
        self.assertEqual((s.pointer,s.meter,s.events,s.cost,s.state),(12,0xccc,0xaa,0x234567,1))
        for word in (0,1<<99,1<<116,1<<315):
            with self.assertRaises(OSError):
                Status.decode(status^word if word else 0)

    def test_memory_bounds_before_usb(self):
        bus=Mock()
        device=Console(bus)
        for start,n in ((0,0),(1,32),(-32,32),(0,4),(0,65568),(0x7fffe0,64)):
            with self.assertRaises(ValueError):
                device.block(start,bytes(n))
        self.assertEqual(bus.mock_calls,[])

    def test_hdmi_profile_ack_and_cleanup(self):
        from d16.board import LINK_MODE
        from tools.hdmi import GAME_MODE
        self.assertEqual(LINK_MODE,GAME_MODE)
        device=Console(Mock())
        def status(meter):
            return SimpleNamespace(healthy=True,meter=meter)
        device.scan=Mock(side_effect=[None,None,status(0x886),status(0x08e),status(0xd8e),None])
        device.configure_link()
        self.assertEqual(device.scan.call_args_list,
                         [call(0xad8e),call(0xae01),call(),call(),call(),call(0xae00)])
        device.scan=Mock()
        device.wait=Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            device.configure_link()
        device.scan.assert_called_with(0xae00)

    def test_retry_at_the_same_sdram_address(self):
        device=Console(Mock())
        data=bytes(range(32))
        crc=zlib.crc32(data)
        good=SimpleNamespace(pointer=16,crc=crc)
        short=SimpleNamespace(pointer=15,crc=crc)
        corrupt=SimpleNamespace(pointer=16,crc=crc^1)
        device.scan=Mock()
        device.wait=Mock(side_effect=[short,good,good])
        device.verify=Mock(side_effect=[short,corrupt,good,good])
        with redirect_stdout(StringIO()):
            self.assertTrue(device.block(32,data,reuse=True))
            self.assertFalse(device.block(32,data,reuse=True))
        self.assertEqual(device.scan.call_args_list,[call(0xd101,8)]*3)
        self.assertEqual(device.verify.call_args_list,[call(8,8)]*4)
        self.assertEqual(device.tap.link.write.call_args_list,
            [c for rate in (5,9,14) for c in (call(bytes([0x86,rate,0])),call(packet(data)),
                                                call(bytes([0x86,29,0])))])
        device.tap.link.write.side_effect=[None,OSError("USB"),None]
        with self.assertRaisesRegex(OSError,"USB"):
            device.block(32,data)
        device.tap.link.write.assert_called_with(bytes([0x86,29,0]))

    def test_reconnect_uses_running_cartridge(self):
        board=Mock()
        board.ask.return_value=[0]*6+[0xd016]
        with patch("d16.play.usb_pair",return_value="mock"), \
             patch("d16.play.connect",return_value=nullcontext(board)), \
             patch("d16.play.Console") as device,patch("d16.play.attach") as attach, \
             patch("d16.play.hardware") as image,patch("d16.play.run") as load, \
             redirect_stdout(StringIO()):
            device.return_value.scan.return_value.online=True
            play()
            device.assert_called_once_with(board)
            image.assert_not_called()
            load.assert_not_called()
            attach.assert_called_once_with("mock")
            device.return_value.scan.side_effect=OSError("bad status")
            with self.assertRaisesRegex(OSError,"bad status"):
                play()
            load.assert_not_called()
            board.ask.return_value=[0]*5+[0x4703,0x534c]
            play()
            load.assert_called_once_with("mock",None,reload=False)
            load.reset_mock()
            board.ask.return_value=[0]*5+[0x4704,0x534c]
            with patch("dock.controls.attach") as controls:
                play()
                controls.assert_called_once_with("mock",required=True)
            load.assert_not_called()

    def test_hdmi_paths_reject_bad_wires(self):
        from d16 import audit
        device=SimpleNamespace(getPipSrcWire=lambda name:name[0],
                               getPipDstWire=lambda name:name[1])
        path={"P":"","Q":"PQ","R":"QR"}
        self.assertEqual(audit.path_to(device,path,"R"),["P","PQ","QR"])
        for bad in ({"R":"QS"},{"R":"QR"},{"R":"QR","Q":"RQ"}):
            with self.assertRaises(RuntimeError):
                audit.path_to(device,bad,"R")
        records={str(i):[i] for i in range(89)}
        with patch("d16.audit.BEACON",audit.fingerprint(records)), redirect_stdout(StringIO()):
            pins={audit.DIVIDER+".RESETN":audit.RESET_PATH,**records}
            audit.verify(dict(reversed(list(pins.items()))))
            with self.assertRaisesRegex(RuntimeError,"HDMI routing"):
                audit.verify({**pins,"17":["wrong"]})
            with self.assertRaisesRegex(RuntimeError,"startup route"):
                audit.verify(records)

    def test_hclk_route_rejects_independent_lane(self):
        from d16 import hclk
        module={"netnames":{"fast":{"attributes":{"ROUTING":
            ";".join(f"{w};{p};5" for w,p in hclk.TREE.items())},"bits":[15]}},"cells":{}}
        for n,x in enumerate(hclk.LANE_X):
            module["cells"][f"hdmi.lane[{n}].ser"]={
                "attributes":{"IOLOGIC_FCLK":"HCLK_OUT2" if n==3 else "HCLK_OUT3",
                              "NEXTPNR_BEL":f"X{x}Y54/IOLOGICAO"},"connections":{"FCLK":[15]}}
        with redirect_stdout(StringIO()):
            hclk.verify(module)
        module["cells"]["hdmi.lane[1].ser"]["attributes"]["IOLOGIC_FCLK"]="HCLK_OUT1"
        with self.assertRaisesRegex(RuntimeError,"lane 1"):
            hclk.verify(module)
        attrs=module["netnames"]["fast"]["attributes"]
        attrs["ROUTING"]=attrs["ROUTING"].rsplit(";",3)[0]
        with self.assertRaisesRegex(RuntimeError,"single HCLK"):
            hclk.verify(module)

    def test_unsaved_work_blocks_load(self):
        board=Mock()
        board.ask.return_value=[0]*5+[0x4703,0x534c]
        desktop=SimpleNamespace(status=0,mode=0,mounted=True)
        with patch("tools.beacon.Desktop") as owner, \
             patch("genesis.glimmer.compile_file") as compiler:
            owner.return_value.check.return_value=desktop
            compiler.return_value.symbols={"changed":[3],"task":[4],"modal":[5]}
            for address in (3,4,5):
                board.read.side_effect=lambda a:a==address
                with self.assertRaisesRegex(OSError,"Save your work"):
                    safe_to_start(board)
            board.read.side_effect=lambda _:0
            safe_to_start(board)
            desktop.status=1
            with self.assertRaisesRegex(OSError,"wait"):
                safe_to_start(board)

    def test_recordings_are_player_inputs(self):
        for name,count in (("hangar",603),("episode",11088)):
            frames=recording(name)
            self.assertEqual(len(frames),count)
            self.assertTrue(frames[0][0]&32768)
            self.assertFalse(any(k&16384 or abs(t)>127 for k,t in frames))
            self.assertFalse(any(k&32768 for k,t in frames[1:]))

    def test_private_media(self):
        from tools.pack import FILES
        files={f for f in FILES if f.startswith("build/d16/")}
        self.assertEqual(files,{"build/d16/board.json","build/d16/cart.fs"})
        self.assertFalse(any(f.lower().endswith((".wad","/d16.html")) for f in FILES))
        with TemporaryDirectory() as directory,patch.dict(os.environ,{"DOOMWADDIR":directory}):
            file=Path(directory)/"DOOM1.WAD"
            with self.assertRaises(FileNotFoundError):
                locate(file)
            file.write_bytes(b"not a cartridge")
            self.assertEqual(locate(),file)
            with self.assertRaisesRegex(ValueError,"1.9"):
                Wad(file)
