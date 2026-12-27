"""Instruction-level G16 reference machine. No graphics or game logic here."""
from .isa import Image, ROM_SIZE, signed


class Machine:
    def __init__(self, image):
        self.rom = image.padded() if isinstance(image, Image) else Image(list(image)).padded()
        self.reset()

    def reset(self):
        self.pc = self.a = self.x = self.sp = self.rp = 0
        self.ram = [0] * 4096
        self.stack = [0] * 32
        self.returns = [0] * 32
        self.keys = self.input = self.ticks = self.sound = self.output = self.mode = 0
        self.front, self.back, self.audio, self.stream = [], [], [], []
        self.halted = False
        self.steps = 0

    def step(self):
        if self.halted:
            return
        ins = self.rom[self.pc]
        op, n = ins >> 12, ins & 4095
        a = self.a
        pc = (self.pc + 1) & 16383
        if op == 0:
            if n == 1:
                self.halted = True
            elif n == 2:
                self.front, self.back = self.back[:510], []
                self.mode = self.output & 3
                self.ticks = (self.ticks + 1) & 65535
            elif n == 3:
                self.stack[self.sp] = a
                self.sp = (self.sp + 1) & 31
            elif n == 4:
                self.sp = (self.sp - 1) & 31
                a = self.stack[self.sp]
            elif n == 5:
                self.x = a
            elif n == 6:
                a = self.x
            elif n == 7:
                self.rp = (self.rp - 1) & 31
                pc = self.returns[self.rp]
            elif n == 8:
                a = -a
            elif n == 9:
                a = ~a
            elif n == 10:
                a = int(a == 0)
            elif n == 11:
                a = self.keys
            elif n == 12:
                a = self.ticks
            elif n == 13:
                a = self.rom[a & 16383]
            elif n == 14:
                if len(self.back) < 510:
                    self.back.append(a)
            elif n == 15:
                self.sound = a
                self.audio.append(a)
            elif 16 <= n <= 31:
                self.sp = (self.sp - 1) & 31
                left = self.stack[self.sp]
                if n == 16: a = left + a
                elif n == 17: a = left - a
                elif n == 18: a = left & a
                elif n == 19: a = left | a
                elif n == 20: a = left ^ a
                elif n == 21: a = left << (a & 15)
                elif n == 22: a = left >> (a & 15)
                elif n == 23: a = int(left == a)
                elif n == 24: a = int(left != a)
                elif n == 25: a = int(signed(left) < signed(a))
                elif n == 26: a = int(signed(left) <= signed(a))
                elif n == 27: a = int(signed(left) > signed(a))
                elif n == 28: a = int(signed(left) >= signed(a))
                elif n == 29: a = int(left < a)
                elif n == 30: a = int(left > a)
                elif n == 31: a = signed(left) >> (a & 15)
            elif n == 32:
                a = self.rom[pc]
                pc = (pc + 1) & 16383
            elif n == 33:
                a = self.input
            elif n == 34:
                self.output = a
                self.stream.append(a)
            elif n == 35:
                pc = a & 16383
            elif n == 36:
                self.x = (self.x + 1) & 65535
            elif n == 37:
                self.x = (self.x - 1) & 65535
        elif op == 1: a = n
        elif op == 2: a = self.ram[n]
        elif op == 3: self.ram[n] = a
        elif op == 4: a = self.ram[(n + self.x) & 4095]
        elif op == 5: self.ram[(n + self.x) & 4095] = a
        elif op == 6: a += n - 4096 if n >= 2048 else n
        elif op == 7:
            if a == 0:
                pc = (pc + (n - 4096 if n >= 2048 else n)) & 16383
        else:
            if op >= 12:
                self.returns[self.rp] = pc
                self.rp = (self.rp + 1) & 31
            pc = ins & 16383
        self.a, self.pc = a & 65535, pc
        self.steps += 1

    def frame(self, keys=0, limit=150000, observer=None):
        self.keys = keys & 65535
        self.audio.clear()
        frame = self.ticks
        start = self.steps
        while not self.halted and frame == self.ticks:
            if self.steps - start >= limit:
                raise TimeoutError(f"Frame instruction budget exceeded at {self.pc:04x}")
            if observer:
                observer(self)
            self.step()
        return self.steps - start

    def state(self):
        return (self.pc, self.a, self.x, self.sp, self.rp, self.ticks, self.sound,
                self.output, int(self.halted))
