import unittest
from tools.pad import Pad
from tools.pad_audio import Events


class Sink:
    def __init__(self):
        self.masks, self.codes = [], []

    def keys(self,value):
        self.masks.append(value)

    def character(self,value):
        self.codes.append(value)


class KeyboardTests(unittest.TestCase):
    def test_sound_sequence(self):
        events=Events()
        def observe(n,sfx):
            return events.accept(dict(event=n,effect=sfx))
        self.assertIsNone(observe(253,3))  # Don't play a stale sound on connect.
        self.assertIsNone(observe(253,3))
        self.assertEqual(observe(254,1),1)
        self.assertEqual(observe(255,1),1)
        self.assertEqual(observe(0,6),6)
        self.assertEqual(observe(3,4),4)
        self.assertEqual(events.skipped,2)
        self.assertIsNone(observe(4,99))
        self.assertIsNone(observe(0,0))    # Hardware reset.
        self.assertEqual(observe(1,5),5)
        self.assertEqual(events.skipped,2)

    def test_press_release_and_chord(self):
        sink=Sink()
        pad=Pad(sink)
        pad.press("Left")
        pad.press("space"," ")
        self.assertEqual(pad.poll(1),5)
        pad.release("space")
        self.assertEqual(pad.poll(1.005),5)
        self.assertEqual(pad.poll(1.03),1)
        pad.press("a")
        pad.release("Left")
        self.assertEqual(pad.poll(1.05),1)
        pad.release("a")
        self.assertEqual(pad.poll(1.06),0)
        pad.press("p")
        pad.release("p")
        self.assertEqual(pad.poll(1.08),16)
        self.assertEqual(pad.poll(1.11),0)
        pad.press("Escape")
        pad.clear()
        self.assertEqual(pad.poll(1.13),0)
        self.assertEqual(sink.masks,[5,1,0,16,0,0])

    def test_typing_does_not_steer(self):
        sink=Sink()
        pad=Pad(sink)
        pad.typing=True
        for ch in "add":
            pad.press(ch,ch)
        pad.press("Return","")
        for i in range(20):
            self.assertEqual(pad.poll(1+i*.009),0)
        self.assertEqual(bytes(sink.codes),b"ADD\r")
        pad.press("Escape")
        self.assertEqual(pad.poll(2),32)
        pad.clear()
        self.assertEqual(sink.masks[-1],0)
