"""Replace a volatile G16 cartridge or compile Glimmer on a physical Tang Nano 20K."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import time

from .board import connect, word_hash
from .disk import Output, sectors
from .fpga import BUILD, ROOT

PLAY, LOADER, READ, WRITE, DONE, FAULT, BUSY = range(7)
SECTOR = struct.Struct("<32H")
RESPONSE = struct.Struct("<64sHHIIBBH")
ZERO = bytes(64)


def words(path):
    source = path.read_text(encoding="ascii").split()
    if not 0 < len(source) <= 16384 or any(not re.fullmatch("[0-9a-fA-F]{1,4}", s) for s in source):
        raise ValueError("Expected 1 to 16384 hexadecimal G16 words")
    return [int(s, 16) for s in source]


def save(path, image):
    path.write_text("".join(f"{v:04x}\n" for v in image), encoding="ascii", newline="\n")


@dataclass
class Packet:
    data: bytes
    serial: int
    check: int
    sector: int
    steps: int
    state: int
    bits: int
    signature: int

    @classmethod
    def decode(cls, raw):
        if (raw >> 112) & 0xffff != 0x4716:
            raise OSError("G16 probe missing. Run Load FPGA first.")
        packet = cls(*RESPONSE.unpack((raw >> 128).to_bytes(80, "little")))
        if packet.signature != 0x4616 or not 11 <= packet.bits <= 14:
            raise OSError("Run Load FPGA.cmd first. The HDMI sound build has a fixed cartridge.")
        return packet


class Volume:
    """A zero-filled 24-bit word disk backed by 64-byte sectors."""
    def __init__(self, path):
        self.blocks = {}
        for address, value in sectors(path):
            index = address >> 5
            if index not in self.blocks:
                self.blocks[index] = bytearray(64)
            struct.pack_into("<H", self.blocks[index], 2*(address & 31), value)

    def read(self, index):
        if not 0 <= index < (1 << 19):
            raise OSError("Invalid disk sector")
        return self.blocks.get(index, ZERO)

    def write(self, index, data):
        if not (32 << 11) <= index < (1 << 19) or len(data) != 64:
            raise OSError("Invalid sector or write into the read-only source volume")
        self.blocks[index] = data

    def result(self, steps):
        report = SECTOR.unpack(self.read(255 << 11))
        size, ram, error, file, line, tokens, _, _, start = report[:9]
        if error:
            record = (file << 2)
            raw = b"".join(self.read(record+i) for i in range(4))
            name = "".join(chr(c) for c in struct.unpack("<128H", raw) if c)
            raise ValueError(f"{name or 'source'}:{line} Forge diagnostic {error}")
        if not 0 < start <= size <= 16384 or ram > 4096:
            raise OSError(f"Invalid compiler report {report[:9]}")
        rom = []
        for i in range((size + 31) // 32):
            rom.extend(SECTOR.unpack(self.read((200 << 11) + i)))
        return Output(rom[:size], steps, ram, tokens, start)


class Workshop:
    def __init__(self, board):
        self.board = board
        self.bits = self.exchange().bits
        self.capacity = 1 << self.bits
        # Shift two complete patterns out of the far end, with command
        # bits left at zero. Refuse to load if even one edge was lost.
        for data in (bytes([0x55, 0xaa])*32, bytes(range(64))):
            test = int.from_bytes(data, "little")
            if self.board.tap.exchange(test, 161) >> 769 != test:
                raise OSError("Extended ER1 shift test failed. Reload the verified SRAM image.")

    def exchange(self, command=0, serial=0, check=0, data=ZERO):
        if len(data) != 64:
            raise ValueError("A sector must contain 32 words")
        body = int.from_bytes(data, "little")
        request = command << 544 | serial << 528 | check << 512 | body
        # 768-bit user scan. One pad bit at each end of the TAP path.
        return Packet.decode(self.board.tap.exchange(request << 207, 96) >> 1)

    def poll(self, previous, timeout=3.0):
        # The host and 27 MHz disk controller have unrelated clocks. A
        # capture taken as a message becomes ready can mix old and new
        # status bits. Only accept a stationary mailbox, even for a fault.
        end = time.monotonic() + timeout
        candidate = None
        while time.monotonic() < end:
            p = self.exchange()
            if p.state == BUSY or (p.state != FAULT and p.serial == previous):
                candidate = None
                continue
            if p != candidate:
                candidate = p
                continue
            if p.state == FAULT:
                raise OSError(f"Disk protocol fault after {p.steps:,} instructions")
            if previous is not None and p.serial != (previous + 1) & 0xffff:
                raise OSError(f"Unexpected message {p.serial} after {previous}")
            return p
        raise TimeoutError(f"No Workshop response after message {previous}")

    def upload(self, image, *, compiler=False):
        if not 0 < len(image) <= self.capacity:
            raise ValueError(f"This board has room for {self.capacity} words, image has {len(image)}")
        if any(not 0 <= v <= 65535 for v in image):
            raise ValueError("Non-word in cartridge")
        # Every unused ROM word is HALT, including the tail of a shorter replacement.
        image = list(image) + [1] * (self.capacity-len(image))
        before = self.exchange(0x6e10, 0x474e, 0x1616)
        p = self.poll(before.serial)
        if p.state != LOADER:
            raise OSError("Cartridge loader did not take control")
        self.board.control(0)
        for i in range(0, self.capacity, 32):
            sector = i >> 5
            block = SECTOR.pack(*image[i:i+32])
            self.exchange(0x7000 | sector, p.serial, data=block)
            p = self.poll(p.serial)
            if p.state != LOADER or p.sector != sector or p.data != block:
                raise OSError(f"Program RAM readback mismatch at word {i:04x}")
        self.exchange(0x6e12 if compiler else 0x6e11, p.serial)
        if not compiler:
            time.sleep(.05)
            if self.exchange().state != PLAY:
                raise OSError("Cartridge did not start")
        print(f"Read back all {self.capacity:,} program words from FPGA RAM", flush=True)
        return p.serial

    def compile(self, compiler, path, timeout=240):
        volume = Volume(path)
        print(f"Running Forge on the Tang Nano 20K for {path.name}", flush=True)
        last = self.upload(compiler, compiler=True)
        start = time.monotonic()
        reads = writes = 0
        while time.monotonic()-start < timeout:
            packet = self.poll(last)
            last = packet.serial
            if packet.state == READ:
                block = volume.read(packet.sector)
                self.exchange(0x9001, last, word_hash(SECTOR.unpack(block)), block)
                reads += 1
            elif packet.state == WRITE:
                if word_hash(SECTOR.unpack(packet.data)) != packet.check:
                    raise OSError("Invalid transfer from the board")
                volume.write(packet.sector, packet.data)
                self.exchange(0x9002, last, packet.check)
                writes += 1
            elif packet.state == DONE:
                result = volume.result(packet.steps)
                print(f"FPGA produced {len(result.words):,} words in {packet.steps:,} instructions, "
                      f"{reads:,} sector reads, {writes:,} writes, {time.monotonic()-start:.1f} s", flush=True)
                return result
            else:
                raise OSError(f"Unexpected compiler state {packet.state}")
        raise TimeoutError(f"Compiler has not finished after {timeout} seconds")


def bootstrap(slot, seed, game):
    stage = seed
    for number in (1, 2):
        stage = slot.compile(stage, ROOT / "compiler/forge.gl").words
        save(BUILD / f"chip.stage{number}.hex", stage)
        if stage != seed:
            raise AssertionError(f"FPGA compiler generation {number} differs from the seed")
        print(f"PASS physical G16 generation {number} equals seed", flush=True)
    rom = slot.compile(stage, ROOT / "software/boot.gl").words
    save(BUILD / "chip.boot.hex", rom)
    if rom + [1]*(len(game)-len(rom)) != game:
        raise AssertionError("FPGA-compiled game differs from original")
    print("PASS physical G16 built the original game and OS", flush=True)
    return rom


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("file", nargs="?", type=Path, help="Glimmer entry point or G16 .hex")
    source.add_argument("--game", action="store_true", help="restore the original Sundiver game")
    source.add_argument("--choose", action="store_true", help="choose a file using the desktop")
    source.add_argument("--check", action="store_true", help="check the USB probe without replacing a cartridge")
    source.add_argument("--bootstrap", action="store_true", help="self-compile twice then build the game")
    ap.add_argument("--serial")
    ap.add_argument("--load", action="store_true", help="first reconfigure SRAM with build/genesis.fs")
    ap.add_argument("--output", type=Path, help="also save compiled words as a .hex file")
    ap.add_argument("--build-only", action="store_true", help="restore Sundiver after compilation")
    args = ap.parse_args()
    if args.choose:
        from tkinter import Tk, filedialog
        root = Tk()
        root.withdraw()
        filename = filedialog.askopenfilename(parent=root,
            title="Run on the Tang Nano 20K  /  Replaces the current cartridge",
            filetypes=[("Genesis cartridges", "*.hex *.gl"), ("Glimmer", "*.gl"), ("ROM", "*.hex")])
        root.destroy()
        if not filename:
            return
        args.file = Path(filename)
    if args.check and args.load:
        ap.error("Use --check on an already loaded board")
    if args.file and args.file.suffix.lower() not in (".gl", ".hex"):
        ap.error("Use a .gl or .hex cartridge")
    if args.output and (args.output.suffix.lower() != ".hex" or args.output.exists()):
        ap.error("Select a new .hex file for --output")
    game = words(BUILD / "program.hex")
    seed = words(BUILD / "forge.hex")
    image = game
    if args.file:
        if not args.file.is_file():
            ap.error("Input file does not exist")
        if args.file.suffix.lower() == ".hex":
            image = words(args.file)
    with connect(args.serial, BUILD / "genesis.fs" if args.load else None) as board:
        slot = Workshop(board)
        if args.check:
            print(f"USB probe passed, {slot.capacity:,} program words available")
            print("Video", board.video())
            return
        try:
            if args.bootstrap:
                image = bootstrap(slot, seed, game)
            elif args.file and args.file.suffix.lower() == ".gl":
                image = slot.compile(seed, args.file).words
            if args.output:
                save(args.output, image)
            slot.upload(game if args.build_only else image)
            print("Video", board.video())
        except (Exception, KeyboardInterrupt):
            print("Restoring Sundiver", flush=True)
            slot.upload(game)
            raise


if __name__ == "__main__":
    main()
