"""Exercise the TV loader and recovery commands without touching a USB device."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from tools import board, hdmi


class Monitor:
    """Model the ER1 register boundary. Each scan returns the previous snapshot."""
    def __init__(self, *, sound=True, reject=False, lost_clock=False):
        self.sound = sound
        self.reject = reject
        self.locked = not lost_clock
        self.mode = 0
        self.page = 0
        self.last = 0
        self.commands = []

    def user(self, command, size):
        if size != 16:
            raise AssertionError("The TV image has the short scan register")
        self.commands.append(command)
        result = self.last | (0x4716 << 112)
        if command == 0x5003:
            self.last = 4 if self.locked else 0
            if self.sound:
                values = [81,self.mode,0xe2,0x4d,0xdf,0xd0,0xd6,0x29]
                self.last |= values[self.page] << 4
                if self.mode in (0x8e,0x4e):
                    self.last |= 0x8000
        elif command >> 8 == 0xae and self.sound:
            self.page = command & 7
        elif command >> 8 == 0xad and self.sound and not self.reject:
            self.mode = command & 255
        return result


class HdmiTests(TestCase):
    @patch("tools.hdmi.time.sleep")
    def test_loader(self, sleep):
        for flag, name, mode in [("--load", "genesis.fs", 0),
                                 ("--load-audio", "genesis-audio.fs", 0x8e)]:
            tap = Monitor(sound=bool(mode))

            @contextmanager
            def connect(serial, path):
                self.assertIsNone(serial)
                self.assertEqual(path, board.BUILD / name)
                yield board.Board(tap)

            with patch.object(board,"connect",connect), patch("sys.argv",["tools.board",flag]):
                with redirect_stdout(StringIO()) as messages:
                    board.main()
                self.assertEqual("sound enabled" in messages.getvalue(),bool(mode))
            self.assertEqual(tap.mode,mode)
            self.assertEqual(tap.page,0)
            self.assertEqual([c for c in tap.commands if c>>8==0xad],[0xad8e] if mode else [])
            self.assertFalse(any(c>>12 in (1,2,3) for c in tap.commands))
        sleep.assert_called_once()

    def test_automatic_sound_needs_no_mode_command(self):
        for locked in (True,False):
            tap=Monitor(lost_clock=not locked)
            tap.mode=hdmi.GAME_MODE
            if locked:
                with redirect_stdout(StringIO()):
                    hdmi.enable_game_audio(board.Board(tap))
            else:
                with self.assertRaisesRegex(OSError,"startup link"):
                    hdmi.enable_game_audio(board.Board(tap))
            self.assertEqual(tap.page,0)
            self.assertFalse(any(c>>8==0xad for c in tap.commands))

    @patch("tools.hdmi.time.sleep")
    def test_live_controls(self, _):
        tap=Monitor()
        live=board.Board(tap)
        for requested in (0x4e,0,0x8e,0):
            self.assertEqual(hdmi.select_profile(live,requested),(requested,0xd0df4de2))
            self.assertEqual(tap.page,0)
            self.assertEqual(live.ports()["samples"],81)
        self.assertEqual([c for c in tap.commands if c>>8==0xad],[0xad4e,0xad00,0xad8e,0xad00])

    @patch("tools.hdmi.time.sleep")
    def test_mode_failure(self, _):
        legacy=Monitor(sound=False)
        with self.assertRaisesRegex(OSError,"Load HDMI Sound"):
            hdmi.enable_game_audio(board.Board(legacy))
        self.assertFalse(any(c>>8==0xad for c in legacy.commands))
        for tap in (Monitor(reject=True),Monitor(lost_clock=True)):
            with self.assertRaises(OSError):
                hdmi.enable_game_audio(board.Board(tap))
            self.assertEqual(tap.commands[-1],0xad00)
            self.assertEqual(tap.page,0)

    def test_physical_signatures(self):
        # Captured independently from a quiet title on 19F8 on the Tang.
        self.assertEqual(list(hdmi.signatures(0)),[0xd0df4de2])
        self.assertEqual(set(hdmi.signatures(hdmi.GAME_MODE)),{
            0x1620fac6,0x3a2a9d34,0x4bddc8bd,0x657dd628,0xb1ffa40d,0xe95266e8})
