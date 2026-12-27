"""Optional Windows sound for the USB controller. No system mixer changes."""
from array import array
import ctypes as c
from functools import lru_cache
import os
from pathlib import Path
import sys


@lru_cache(maxsize=8)
def voice(effect):
    """One interleaved, signed 16-bit stereo effect at 48,000 frames/s."""
    if effect not in range(1,9):
        raise ValueError("Expected SFX 1 through 8")
    k=effect-1
    decay=(4,4,5,6,6,6,5,7)[k]
    frequency=(391468,149000,62000,55000,77000,45500,178000,116000)[k]
    sweep=(-88,-29,-6,-3,9,17,47,-3)[k]
    phase=0 if effect==6 else 1<<22
    random=0xabc1^(k*0x2492)
    filter_state=0
    pcm=array("h")
    for t in range(256<<decay):
        n=phase>>15
        wave=n-128 if n<256 else 383-n
        if effect==1:
            wave>>=1
        elif effect in (2,3,4):
            wave=(filter_state>>8)+(wave>>2)
            signed=random-65536 if random&32768 else random
            filter_state+=((signed>>1)-filter_state)>>(1,2,4)[effect-2]
            for _ in range(8):
                random=((random<<1)|((random&0xb400).bit_count()&1))&65535
        elif effect==6:
            wave=((phase>>16)+128)%256-128
        amplitude=t*8 if t<32 else 255-(t>>decay)
        loud=wave*amplitude>>3
        soft=loud-(loud>>2)
        pcm.append(soft if effect in (3,6) else loud)
        pcm.append(soft if effect in (2,7) else loud)
        phase=(phase+frequency)&0xffffff
        frequency+=sweep
    if sys.byteorder=="big":
        pcm.byteswap()
    return pcm.tobytes()


class Events:
    """Port 3 holds the most recent command and an eight-bit sequence number."""
    def __init__(self):
        self.last=None
        self.skipped=0

    def accept(self, ports):
        old,self.last=self.last,ports["event"]
        if old is None or self.last==old:
            return None
        effect=ports["effect"]
        if effect not in range(1,9):
            return None
        self.skipped+=((self.last-old)&255)-1
        return effect


class _Format(c.Structure):
    _pack_=1
    _fields_=[("format",c.c_uint16),("channels",c.c_uint16),("rate",c.c_uint32),
              ("bytes_sec",c.c_uint32),("align",c.c_uint16),("bits",c.c_uint16),
              ("extra",c.c_uint16)]


class _Header(c.Structure):
    _fields_=[("data",c.c_void_p),("size",c.c_uint32),("recorded",c.c_uint32),
              ("user",c.c_size_t),("flags",c.c_uint32),("loops",c.c_uint32),
              ("next",c.c_void_p),("reserved",c.c_size_t)]


class _Caps(c.Structure):
    _fields_=[("mid",c.c_uint16),("pid",c.c_uint16),("version",c.c_uint32),
              ("name",c.c_wchar*32),("formats",c.c_uint32),("channels",c.c_uint16),
              ("reserved",c.c_uint16),("support",c.c_uint32)]


def winmm():
    if os.name!="nt":
        raise OSError("PC sound requires Windows")
    return c.WinDLL(str(Path(os.environ["SystemRoot"])/"System32"/"winmm.dll"))


def devices():
    """Default system endpoint, then explicit alternatives like headphones."""
    dll=winmm()
    options={-1:"Windows default"}
    for i in range(dll.waveOutGetNumDevs()):
        caps=_Caps()
        if not dll.waveOutGetDevCapsW(c.c_size_t(i),c.byref(caps),c.sizeof(caps)):
            options[i]=f"{i+1} · {caps.name}"
    return options


class Output:
    """Each effect owns a prepared WinMM buffer. A retrigger restarts only it."""
    def __init__(self, device=-1, samples=voice):
        self.dll=winmm()
        self.voices={}
        self.events=Events()
        fmt=_Format(1,2,48000,192000,4,16,0)
        try:
            for effect in range(1,9):
                data=samples(effect)
                buf=c.create_string_buffer(data,len(data))
                header=_Header(c.addressof(buf),len(data))
                handle=c.c_void_p()
                self.check(self.dll.waveOutOpen(c.byref(handle),c.c_uint(device),c.byref(fmt),
                                                c.c_size_t(0),c.c_size_t(0),0))
                self.voices[effect]=(handle,header,buf)
                self.check(self.dll.waveOutPrepareHeader(handle,c.byref(header),c.sizeof(header)))
        except BaseException:
            self.close()
            raise

    def check(self, result):
        if result:
            msg=c.create_unicode_buffer(256)
            self.dll.waveOutGetErrorTextW(result,msg,len(msg))
            raise OSError(f"Windows sound {result}. {msg.value}")

    def play(self, effect):
        handle,header,_=self.voices[effect]
        if header.flags&0x10:  # WHDR_INQUEUE
            self.check(self.dll.waveOutReset(handle))
        self.check(self.dll.waveOutWrite(handle,c.byref(header),c.sizeof(header)))

    def observe(self, ports):
        effect=self.events.accept(ports)
        if effect:
            self.play(effect)

    def close(self):
        for handle,header,_ in self.voices.values():
            self.dll.waveOutReset(handle)
            if header.flags&2:  # WHDR_PREPARED
                self.dll.waveOutUnprepareHeader(handle,c.byref(header),c.sizeof(header))
            self.dll.waveOutClose(handle)
        self.voices.clear()
