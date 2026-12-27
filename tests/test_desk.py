"""Exercise UART reports from the same PC sender used in the foreground window."""
from unittest import TestCase
from unittest.mock import patch
from genesis.machine import Machine
from tools import desk
from tools.build import cartridge
from tools.endurance import state_vector
from tools.fpga import BUILD,run


class Sink:
    def __init__(self):
        self.sent=[]

    def write(self,data):
        self.sent.append(data)


def checksum(data):
    # Independent polynomial division, MSB first, including all check bits.
    bits=int.from_bytes(data,"big")
    while bits>255:
        bits^=0x107<<(bits.bit_length()-9)
    return bits


def decode(frame):
    assert frame[:1]==frame[-1:]==b"\xc0"
    raw=frame[1:-1].replace(b"\xdb\xdc",b"\xc0").replace(b"\xdb\xdd",b"\xdb")
    assert len(raw)==7 and raw[0]==71 and checksum(raw)==0
    return raw[1],raw[2],raw[3],raw[4]+raw[5]*256


class InputTests(TestCase):
    def test_pixels_and_limits(self):
        for n in range(57600):
            frame=desk.report(128,4,65,(n%320,n//320))
            self.assertEqual(decode(frame),(128,4,65,n+1))
        for args in ((128,),(64,),(1,128),(0,0,127),(0,0,0,(320,0)),(0,0,0,(-1,0))):
            with self.assertRaises(ValueError):
                desk.report(*args)
        for w,h in [(640,360),(1920,1080),(1600,1200),(2560,1080)]:
            self.assertEqual(desk.locate(w//2,h//2,w,h),(160,90))
        self.assertIsNone(desk.locate(20,12,1600,1200))
        self.assertIsNone(desk.locate(0,53,2560,1080))
        self.assertEqual(desk.locate(639,359,640,360),(319,179))

    def test_keyboard_wheel_click_and_focus(self):
        sink=Sink()
        pad=desk.Inputs(sink)
        pad.press("a","a")
        pad.press("Up")
        pad.press("a","a")
        pad.release("Up")
        pad.poll(1)
        self.assertEqual(decode(sink.sent[-1]),(1,1,65,0))
        pad.poll(1.035)
        self.assertEqual(decode(sink.sent[-1]),(0,1,65,0))
        pad.release("a")
        pad.point=(27,11)
        pad.press("mouse1")
        pad.release("mouse1")
        pad.point=None
        pad.poll(2)
        self.assertEqual(decode(sink.sent[-1]),(128,0,0,3548))
        pad.poll(2.03)
        self.assertEqual(sink.sent[-1],desk.report())
        pad.scroll(-120)
        pad.scroll(-120)
        for t in range(5):
            pad.poll(3+t*.032)
        self.assertEqual([decode(v)[0] for v in sink.sent[-4:]],[2,0,2,0])
        pad.press("p","p")
        pad.press("x","x")
        pad.poll(4)
        pad.clear()
        self.assertFalse(pad.text or pad.held or pad.wheel or pad.point)
        pad.poll(4.09)
        self.assertEqual(sink.sent[-2:],[desk.report()]*2)

    def test_old_board_no_blind_writes(self):
        with patch.object(desk,"Link") as link,patch.object(desk,"connect") as connect:
            connect.return_value.__enter__.return_value.inputs.side_effect=OSError("old board")
            with self.assertRaisesRegex(OSError,"old board"):
                with desk.serial_input():
                    self.fail("old receiver accepted")
            link.return_value.__enter__.return_value.write.assert_not_called()

    def test_serial_handshake_and_release(self):
        with patch.object(desk,"Link") as link,patch.object(desk,"connect") as connect:
            uart=link.return_value.__enter__.return_value
            uart.serial="paired"
            board=connect.return_value.__enter__.return_value
            board.inputs.side_effect=[dict(accepted=65535),dict(accepted=0)]
            with self.assertRaisesRegex(RuntimeError,"close"):
                with desk.serial_input() as stream:
                    connect.assert_called_once_with("paired")
                    stream.write(desk.report(1))
                    raise RuntimeError("close")
            self.assertEqual([args[0] for args,kw in uart.write.call_args_list],
                             [desk.report(),desk.report(1),desk.report()])

    def test_uart(self):
        invalid=bytearray(desk.report(2,4,66,(50,89)))
        invalid[3]^=1
        # Include reports with valid CRC but invalid semantics.
        def malformed(common,pixel):
            data=bytes((71,common,0,0,pixel&255,pixel>>8))
            seq=data+bytes([checksum(data+b"\0")])
            self.assertNotIn(192,seq)
            self.assertNotIn(219,seq)
            return b"\xc0"+seq+b"\xc0"
        k=0xdbc0-1
        frames=[desk.report(129,2,68,(k%320,k//320)),desk.report(0,0,65,(319,179)),
                invalid,b"\xc0\x47\xc0",b"\xc0\x47\xdb\x22\xc0",b"\xc0abcdefgh\xc0",
                malformed(128,0),malformed(64,1),malformed(0,57601)]
        frames.extend(desk.report(32,1,48+i,(0,0)) for i in range(17))
        frames.extend([desk.report(32,0,13),desk.report(0,4,0,(0,0))])
        stream=b"".join(bytes([len(f)])+f for f in frames)
        BUILD.mkdir(exist_ok=True)
        (BUILD/"reports.hex").write_text("".join(f"{v:02x}\n" for v in stream),encoding="ascii")
        run(["iverilog","-g2012","-s","desk_tb","-o","build/desk.vvp","rtl/serial.v","tests/desk_tb.v"])
        log=run(["vvp","build/desk.vvp",f"+N={len(stream)}"])
        self.assertIn("PASS USB serial",log)

    def test_uart_through_beacon(self):
        program=cartridge()
        machine=Machine(program.image)
        addresses=[program.symbols[s][0] for s in ("task","result","fault")]
        rows=[]
        vectors=bytearray()
        keys=aux=0
        def frame(common=0,game=0,char=0,point=None):
            nonlocal keys,aux
            # The CPU consumes the previous swap's inputs. The only stimulus
            # on the Verilog side is an 8N1 bit stream before acknowledging SHOW.
            machine.input=aux
            cost=machine.frame(keys)
            serial=desk.report(common,game,char,point)
            pixel=1+point[0]+point[1]*320 if point else 0
            typing=machine.output&256
            keys=common|(0 if typing else game)|((pixel&255)<<8)
            vectors.extend(state_vector(machine,cost,keys))
            low=(((aux^128)&128)|char) if typing and char else aux&255
            aux=(pixel&0xff00)|low
            state=[machine.ram[a] for a in addresses]
            values=[keys,aux,cost,machine.output,*state]
            words=machine.front
            objects=[lo|(hi<<16) for lo,hi in zip(words[::2],words[1::2])]
            rows.append(" ".join([*(f"{v:x}" for v in values),str(len(objects)),str(len(serial)),
                                  *(f"{v:x}" for v in objects+list(serial))]))
        frame(128,point=(149,169))
        frame()
        self.assertEqual(machine.ram[addresses[0]],2)
        frame(128,point=(97,119))
        frame()
        self.assertEqual(machine.ram[addresses[0]],5)
        for i,c in enumerate("NEW\r10 LET A=1000\r20 PRINT A*2+26\r30 END\r"):
            frame(game=desk.PLAY.get(c.lower(),0),char=ord(c),point=(i*59%320,i*53%180))
        frame()
        frame(128,point=(21,118))
        for _ in range(6):
            frame()
        self.assertEqual([machine.ram[a] for a in addresses],[5,2026,0])
        header=" ".join(map(str,(len(rows),*addresses)))
        (BUILD/"desk-system.txt").write_text("\n".join([header,*rows])+"\n",encoding="ascii")
        run(["iverilog","-g2012","-DGENESIS_AUDIO","-s","desk_system_tb","-o","build/desk-system.vvp",
             "rtl/serial.v","rtl/top.v","rtl/video.v","rtl/probe.v","rtl/cpu.v","rtl/system.v",
             "tests/desk_system_tb.v"])
        self.assertIn("BASIC result 2026",run(["vvp","build/desk-system.vvp"]))
        # Replay the same observed port words through the instruction and
        # NAND engines. This also checks every RAM word, stack and pixel.
        (BUILD/"desk-uart.frames").write_bytes(vectors)
        log=run(["node","tests/endurance.js","desk-uart",str(len(rows)),str(machine.steps)])
        self.assertIn("PASS NAND and JS ISA desk-uart",log)
