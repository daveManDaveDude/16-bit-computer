"""Resident integration checks. Synthetic cartridge and NOR, no hardware or WAD."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from dock import board, controls, install, media, pack, replay, signal
from d16.board import report
from tools import desk, flash, station, tang
from tools.desk import CTRL, EDIT, report_hd
from tests.test_flash import Cable, image


def disc(data):
    return data+struct.pack(">II",station.MAGIC,station.crc(data))+bytes([255])*(flash.SECTOR-8)


def simulation(original, payload, config):
    """Trace all real SPI commands for stage, install and rollback on the virtual cable."""
    cable = Cable(original)
    cable.allow_dock = True
    tap = flash.Tap(cable)
    with tempfile.TemporaryDirectory() as tmp, patch("tools.flash.time.sleep",lambda _:None):
        folder = Path(tmp)
        with patch.object(tap,"load") as test_load:
            install.change(tap,cable.serial,"stage",payload,config,folder)
            test_load.assert_called_once_with(config[0])
        staged, pages = install.plan(original,*payload)
        assert cable.data == staged
        assert cable.writes == [(2,p) for p in pages]
        assert install.plan(staged,*payload) == (staged,[])
        assert cable.reboots == 0
        first, = folder.glob("*/startup.bin")
        assert flash.load_backup(first,cable.serial) == original
        cable.allow_dock = False
        install.change(tap,cable.serial,"install",payload,config,folder)
        second, = set(folder.glob("*/startup.bin"))-{first}
        assert flash.load_backup(second,cable.serial) == staged
        installed = install.startup(*config[1:])+staged[flash.STREAM_SIZE:]
        assert cable.data == installed and cable.reboots == 1
        # Restore Startup restores only FPGA sectors and keeps newer user files.
        chip = flash.BootFlash(tap)
        chip.begin()
        code = chip.replace(installed,original[:flash.STREAM_SIZE]+installed[flash.STREAM_SIZE:flash.WINDOW])
        chip.reload(code)
        assert cable.data == staged and cable.reboots == 2 and code == install.OLD
        return len(pages)


class ResidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = bytearray(media.CART_SIZE)
        raw[0:4] = b"TEST"
        raw[0x545678] = 42
        raw[-1] = 9
        cls.raw = bytes(raw)
        cls.cart = media.pack(cls.raw)
        cls.system = disc(b"TEST"+bytes([255])*(station.SIZE-4))
        old = bytearray(image(install.OLD))
        old[station.BASE:station.END] = disc(bytes(station.SIZE))
        old[station.FILES+400:station.FILES+404] = b"USER"
        cls.old = bytes(old)

    def test_subunit_wall_order_and_integer_queries(self):
        from dock import wiring
        from tools.fpga import run
        run(["node", "tests/depth.js"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(wiring, "WORK", Path(tmp)):
            wiring.adapt()
            model = str(Path(tmp)/"depth.vvp")
            run(["iverilog", "-g2012", "-DRESIDENT", "-DSYNTHETIC_DEPTH", "-s", "tb_rays",
                 "-o", model, "dock/limits.v", "dock/cache.v", str(Path(tmp)/"rays.v"), "d16/tb_rays.v"])
            self.assertIn("Rays passed. 270 exact", run(["vvp",model]))

    def test_mapping_and_sparse_format(self):
        self.assertEqual(media.unpack(self.cart),self.raw)
        self.assertEqual(self.cart[:12],b"G16D\0\0\0\1TSET")
        self.assertEqual(len(self.cart),5*flash.SECTOR)
        addresses = {media.physical(a) for a in range(0,media.CART_SIZE,flash.SECTOR)}
        self.assertEqual(len(addresses),1536)
        self.assertTrue(all(0x100000<=a<flash.CAPACITY and not 0x500000<=a<0x540000
                            for a in addresses))
        self.assertEqual(media.physical(0x500000),0x740000)
        self.assertEqual(media.physical(0x5fffff),0x5fffff)
        for i in (0,4,9,9000,len(self.cart)-1):
            bad=bytearray(self.cart)
            bad[i]^=128
            with self.assertRaises(ValueError):
                media.unpack(bad)
        for bad in (b"",self.cart[:-1],self.cart[:-4096],self.cart+bytes(4096)):
            with self.assertRaises(ValueError):
                media.unpack(bad)
        with self.assertRaises(ValueError):
            media.pack(bytes([1])*media.CART_SIZE)

    def test_flash_roundtrip(self):
        wire = image(0x1688)[:flash.STREAM_SIZE].translate(flash.REVERSE)
        config = Path("test.fs"),wire,0x1688
        with patch("dock.install.read_fs",return_value=config[1:]),redirect_stdout(StringIO()):
            count = simulation(self.old,(self.system,self.cart),config)
        self.assertGreater(count,2)

    def test_stage_is_bounded_and_resumable(self):
        after, pages = install.plan(self.old,self.system,self.cart)
        self.assertEqual(pages[-2:],[media.SYSTEM+station.SIZE,media.CART])
        self.assertEqual(after[:media.SYSTEM],self.old[:media.SYSTEM])
        self.assertEqual(after[media.CART+len(self.cart):],self.old[media.CART+len(self.cart):])
        partial = bytearray(self.old)
        p = pages[0]
        partial[p:p+256] = after[p:p+256]
        self.assertEqual(install.plan(bytes(partial),self.system,self.cart),(after,pages[1:]))
        partial[pages[-3]] = 0x12
        cable = Cable(bytes(partial))
        chip = install.Stage(flash.Tap(cable))
        with self.assertRaisesRegex(ValueError,"Nonblank"):
            chip.stage(bytes(partial),self.system,self.cart)
        for p in (0,station.BASE,station.FILES,media.SYSTEM,media.CART,flash.CAPACITY):
            for data in (None,bytes(256)):
                with self.assertRaises(ValueError):
                    chip._program(p,data)
        self.assertEqual(cable.enables,0)

    def test_refuse_incomplete_install_and_corrupt_write(self):
        wire = image(0x1688)[:flash.STREAM_SIZE].translate(flash.REVERSE)
        config = Path("test.fs"),wire,0x1688
        cable = Cable(self.old)
        tap = flash.Tap(cable)
        payload = self.system,self.cart
        with (patch("dock.install.read_fs",return_value=config[1:]),redirect_stdout(StringIO()),
              tempfile.TemporaryDirectory() as tmp, patch("tools.flash.time.sleep",lambda _:None)):
            with self.assertRaisesRegex(ValueError,"Missing resident data"):
                install.change(tap,cable.serial,"install",payload,config,Path(tmp))
            self.assertEqual(cable.enables,0)
            cable.allow_dock = cable.bad_program = True
            with self.assertRaisesRegex(OSError,"Page verification"):
                install.change(tap,cable.serial,"stage",payload,config,Path(tmp))
            self.assertEqual(cable.enables,1)
        self.assertEqual(cable.data,self.old)
        self.assertEqual(cable.reboots,2)

    def test_windows_num_lock_does_not_block_function_keys(self):
        win=controls.shortcut_mask("win32")
        for state in (8,10,12,0x10008):
            self.assertFalse(state & win)
        self.assertTrue(win & 0x20000)
        self.assertTrue(controls.shortcut_mask("x11") & 8)

    def test_inputs_are_only_ordinary_reports(self):
        uart = Mock()
        uart.read.side_effect = [bytes([k])*3 for k in (controls.DESK,controls.LOADING,controls.GAME,controls.DESK)]
        self.assertEqual(controls.identify(uart),controls.DESK)
        uart.write.assert_not_called()
        pad = controls.Bridge(uart,controls.DESK)
        pad.desk.point = (1110,673)
        pad.press("F4")
        pad.release("F4")
        pad.pump(1)
        self.assertEqual(uart.write.call_args.args[0],report_hd(point=(1110,673),char=30))
        self.assertNotIn(controls.F4,set(CTRL.values())|set(EDIT.values()))
        pad.press("x",ctrl=True)
        pad.release("x")
        pad.pump(1.1)
        self.assertEqual(uart.write.call_args.args[0],report_hd(point=(1110,673),char=24))
        self.assertTrue(pad.status(2))
        n = uart.write.call_count
        pad.press("a","a")
        pad.pump(2)
        self.assertEqual(uart.write.call_count,n)
        self.assertTrue(pad.status(3))
        pad.press("w")
        pad.press("mouse1")
        pad.game.turn = -9
        pad.pump(3)
        self.assertEqual(uart.write.call_args.args[0],report(65,-9))
        pad.press("F12")
        pad.pump(4)
        self.assertEqual(uart.write.call_args.args[0],controls.RETURN)
        count = uart.write.call_count
        pad.pump(4.02)
        self.assertEqual(uart.write.call_count,count)
        self.assertTrue(pad.status(5))
        self.assertEqual(pad.desk.point,(1110,673))
        self.assertFalse(pad.game.held)
        self.assertEqual(uart.write.call_args.args[0],report_hd())

    def test_repeat_deltas_and_attach_during_load(self):
        uart = Mock()
        pad = controls.Bridge(uart,controls.GAME)
        pad.press("a")
        pad.pump(0)
        pad.pump(.01)
        pad.pump(.08)
        self.assertEqual(uart.write.call_count,2)
        for i in range(4):
            pad.game.turn=5
            pad.pump(.09+.01*i)
            self.assertEqual(uart.write.call_args.args[0],report(16,5))
        self.assertEqual(uart.write.call_count,6)
        pad.release("a")
        pad.pump(.14)
        self.assertEqual(uart.write.call_args.args[0],report())
        pad = controls.Bridge(uart,controls.LOADING)
        pad.press("F12")
        uart.read.return_value=bytes([controls.GAME])
        pad.status(.2)
        pad.pump(.2)
        self.assertEqual(uart.write.call_args.args[0],controls.RETURN)

    def test_return_retries_only_until_an_acknowledgement(self):
        uart=Mock()
        pad=controls.Bridge(uart,controls.GAME)
        def poll(now,mode):
            uart.read.return_value=bytes([mode]) if mode else b""
            pad.status(now)
            pad.pump(now)
        def attempts():
            return sum(c.args==(controls.RETURN,) for c in uart.write.call_args_list)
        pad.press("F8")
        poll(1,controls.GAME)
        poll(1.1,controls.GAME)
        poll(1.35,None)
        self.assertEqual(attempts(),1)
        poll(1.4,controls.GAME)
        self.assertEqual(attempts(),2)
        poll(1.5,controls.LOADING)
        poll(2,controls.DESK)
        poll(3,controls.GAME)
        self.assertEqual(attempts(),2)
        pad.press("F12")
        for t in range(5):
            poll(4+t,controls.GAME)
        self.assertEqual(attempts(),5)
        pad.press("F8")
        poll(9,controls.GAME)
        pad.release_all()
        poll(10,controls.GAME)
        self.assertEqual(attempts(),6)

    def test_normal_connection_never_opens_jtag(self):
        uart = Mock()
        uart.read.return_value = b"\xbe"*4
        b=(2,0x04036010,b"virtualB",b"USB Debugger B")
        with (patch("sys.argv",["desk"]),patch.object(tang,"driver"),
              patch.object(tang,"device_list",return_value=[(1,0,b"",b""),b]),
              patch("dock.controls.Link") as link,patch("dock.controls.window") as window,
              patch("tools.desk.connect") as legacy,patch("tools.board.connect") as debug,
              redirect_stdout(StringIO())):
            link.return_value.__enter__.return_value=uart
            desk.main()
            legacy.assert_not_called()
            link.assert_called_once_with("B","virtual")
            window.assert_called_once()
            debug.assert_not_called()

    def test_empty_and_stale_readback(self):
        probe = Mock()
        empty = [0]*7
        valid = [42,43,0x8000,0,0,0,0x44a1]
        probe.ask.side_effect = [empty,empty,valid,valid]
        self.assertEqual(board.read(probe,0x20001,1),[43])
        self.assertEqual(board.read(probe,0x20000,2),[42,43])
        probe.ask.side_effect = [valid]
        with self.assertRaisesRegex(OSError,"Unexpected"):
            board.read(probe,0x20002,2)
        probe.ask.side_effect = [empty]*12
        with self.assertRaisesRegex(OSError,"No tagged"):
            board.read(probe,0x20000,2)

    def test_timing_monitor_never_uses_file_ports(self):
        probe=Mock()
        probe.ask.return_value=[0]*5+controls.REVISION
        with (patch("dock.signal.board.status") as status,
              patch("dock.signal.signatures",return_value=[0x04030201]),
              patch("dock.signal.board.field"),patch("dock.signal.time.sleep"),
              redirect_stdout(StringIO())):
            status.side_effect=[Mock(meter=b) for b in
                                [0xd6,0x29,0x8e,1,2,3,4,0x8e,1,2,3,4]]
            self.assertEqual(signal.inspect(probe,0x8e,1),0x8e)
            self.assertEqual([call.args[0] for call in probe.scan.call_args_list],
                [0x5e06,0x5e07,0x5d8e]+[0x5e01,0x5e02,0x5e03,0x5e04,0x5e05]*2+[0x5e00])
            probe.reset_mock()
            status.side_effect=[Mock(meter=0),Mock(meter=0)]
            with self.assertRaisesRegex(OSError,"analyser"):
                signal.inspect(probe,0x86)
            self.assertEqual([call.args[0] for call in probe.scan.call_args_list],
                             [0x5e06,0x5e07,0x5e00])

    def test_only_the_two_hdmi_banks_take_the_sipeed_constraint(self):
        def bank(xs):
            return Mock(has_true_lvds_outputs=True,has_outputs=False,has_mipi=False,
                        lvds_io_type="LVDS25",bank_vccio="2.5",
                        bels=[Mock(x=x,y=54,idx_str=p) for x in xs for p in ("A","B")])
        banks={4:bank((29,33,39)),5:bank((23,)),6:Mock(has_true_lvds_outputs=False)}
        pack.video_banks(banks)
        for n in (4,5):
            banks[n].force_bank_vccio.assert_called_once_with("3.3")
        banks[6].force_bank_vccio.assert_not_called()
        for prop,value in (("has_outputs",True),("has_mipi",True),("lvds_io_type","LVDS25E"),
                           ("bank_vccio","1.2"),("bels",[]),("has_true_lvds_outputs",False)):
            banks[4].reset_mock()
            banks[5]=bank((23,))
            setattr(banks[5],prop,value)
            with self.subTest(prop=prop),self.assertRaises(ValueError):
                pack.video_banks(banks)
            for n in (4,5,6):
                banks[n].force_bank_vccio.assert_not_called()

    def test_opening_checks_both_game_and_720p(self):
        probe=Mock()
        def view(tick,tag,screen):
            return dict(ticks=tick,signature=tag,screen=screen)
        a,b=view(0,1,9),view(1,2,8)
        expected={1:9,2:8}
        with (patch("dock.signal.board.status",return_value=Mock(playing=True)),
              patch("dock.signal.board.field") as field,patch("dock.signal.time.sleep"),
              redirect_stdout(StringIO())):
            field.side_effect=[a,view(1,2,9),b]
            signal.opening(probe,expected,3)
            field.side_effect=[a,view(1,2,0)]
            with self.assertRaisesRegex(OSError,"720p"):
                signal.opening(probe,expected,2)
            field.side_effect=[view(2,4,9)]
            with self.assertRaisesRegex(OSError,"game frame"):
                signal.opening(probe,expected,1)
            field.side_effect=[a,a]
            with self.assertRaisesRegex(OSError,"all opening"):
                signal.opening(probe,expected,2)
            probe.scan.assert_not_called()

    def test_recorded_game_and_delayed_screen_checks(self):
        frames = [[0, 2, 12, 13, 1], [64, -2, 22, 23, 1]]
        replay.compare(frames, 1, {})
        replay.compare(frames, 2, dict(signature=12))
        replay.compare(frames, 3, dict(signature=22, screen=13))
        replay.compare(frames, 4, dict(screen=23))
        with self.assertRaisesRegex(OSError, "Frame 1 screen"):
            replay.compare(frames, 3, dict(signature=22, screen=23))
        with self.assertRaisesRegex(OSError, "Frame 2 signature"):
            replay.compare(frames, 3, dict(signature=12, screen=13))
        with patch("dock.replay.board.field") as field, patch("dock.replay.time.sleep"):
            field.side_effect = [dict(ticks=t, flags=0) for t in (65535, 0, 2)]
            self.assertEqual(replay.tick(None, 65535)["ticks"], 0)
            with self.assertRaisesRegex(OSError, "missed"):
                replay.tick(None, 0)
            field.side_effect = [dict(ticks=1, flags=0x2000)]
            with self.assertRaisesRegex(OSError, "fault"):
                replay.tick(None, 0)

    def test_late_sample_needs_both_real_pictures(self):
        frames = [[0,0,12,13,1],[0,0,22,23,1]]
        prior = dict(ticks=65535, signature=12, screen=13)
        row = dict(ticks=0, signature=22, screen=23, before=prior)
        self.assertTrue(replay.compare(frames,3,row))
        self.assertFalse(replay.compare(frames,3,dict(row,screen=13)))
        for change in (dict(screen=99),dict(signature=99),dict(ticks=65534)):
            with self.subTest(change=change), self.assertRaisesRegex(OSError, "Frame 1 screen"):
                replay.compare(frames,3,dict(row,before=dict(prior,**change)))
        with self.assertRaisesRegex(OSError, "Frame 1 screen"):
            replay.compare(frames,3,dict(row,screen=99))
        with patch("dock.replay.board.field") as field, patch("dock.replay.time.sleep"):
            field.side_effect = [dict(prior,flags=0),dict(ticks=0,signature=22,screen=23,flags=0)]
            self.assertTrue(replay.compare(frames,3,replay.tick(None,65535)))

    def test_specific_startup_faults(self):
        probe=Mock()
        probe.ask.return_value=[0]*5+controls.REVISION
        for code,reason in [(60,"identify"),(61,"checksum"),(62,"saved file")]:
            with self.subTest(code=code), patch("dock.board.status") as read:
                read.return_value.home=False
                read.return_value.progress=code
                with self.assertRaisesRegex(OSError,reason):
                    board.wait_home(probe)
                read.assert_called_once_with(probe)

    def test_editor_guard(self):
        probe = Mock()
        probe.ask.return_value = [0,0,0xc0,0x306,1,0,0x4243]
        self.assertTrue(board.status(probe).home)
        with patch("dock.board.wait_home"), patch("dock.software.desktop") as source:
            source.return_value.symbols = dict(changed=[2],task=[3],modal=[4])
            probe.read.return_value = 1
            with self.assertRaisesRegex(OSError,"Save"):
                board.safe_to_restart(probe)
            probe.read.return_value = 0
            board.safe_to_restart(probe)
