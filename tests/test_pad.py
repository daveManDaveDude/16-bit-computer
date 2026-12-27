import unittest
from tools.pad import Pad


class Sink:
    def __init__(self):
        self.masks, self.codes = [], []

    def keys(self,value):
        self.masks.append(value)

    def character(self,value):
        self.codes.append(value)


class KeyboardTests(unittest.TestCase):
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
