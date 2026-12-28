"""Create and check a local Beacon + D16 disc for the spare area of the Tang NOR.

This command is offline. It never opens a USB device. Files under build/dock
other than the generic FPGA configuration and its manifest are private.
"""
import argparse
from array import array
from hashlib import sha256
from pathlib import Path
import struct

from d16.assets import Media
from tools import station
from tools.flash import CAPACITY, SECTOR
from tools.fpga import BUILD
from . import WORK, software

SYSTEM = station.FILES_END     # 290000. The installed 55D9 volume stays at 100000.
CART = 0x300000
CART_SIZE = 0x600000
PROGRAM = CART_SIZE - 32768
MAGIC = b"G16D"
TABLES = 0x30000
CELLS = 0x38000


def swap_words(data):
    """Convert between the little-endian memory view and MSB-first x32 words."""
    values = array("I")
    values.frombytes(data)
    if values.itemsize != 4:
        raise RuntimeError("Expected a four-byte unsigned int")
    values.byteswap()
    return values.tobytes()


def physical(addr):
    """Game-only mapping. Keep OS banks 0..7 and Forge's compiled image alive."""
    if addr < 0x100000:
        return addr + 0x600000
    if 0x500000 <= addr < 0x540000:
        return addr + 0x240000
    return addr


def pack(raw):
    """One presence word per 4 KiB. No untrusted pointers, lengths or opcodes."""
    if len(raw) != CART_SIZE:
        raise ValueError("Expected the complete logical cartridge")
    stream = bytearray(MAGIC)
    zero = bytes(SECTOR)
    for i in range(0, CART_SIZE, SECTOR):
        page = raw[i:i+SECTOR]
        stream.extend(struct.pack(">I", int(page != zero)))
        if page != zero:
            stream.extend(swap_words(page))
    stream.extend(struct.pack(">I", station.crc(stream)))
    if CART + len(stream) > CAPACITY:
        raise ValueError("Cartridge exceeds available flash")
    return bytes(stream) + b"\xff" * (-len(stream) % SECTOR)


def unpack(blob):
    if blob[:4] != MAGIC or len(blob) % SECTOR or CART + len(blob) > CAPACITY:
        raise ValueError("Invalid D16 volume")
    data = bytearray(CART_SIZE)
    ptr = 4
    for i in range(0, CART_SIZE, SECTOR):
        present = blob[ptr:ptr+4]
        ptr += 4
        if present == b"\0\0\0\1":
            if ptr+SECTOR > len(blob):
                raise ValueError("Truncated D16 page")
            data[i:i+SECTOR] = swap_words(blob[ptr:ptr+SECTOR])
            ptr += SECTOR
        elif present != bytes(4):
            raise ValueError("Invalid D16 page tag")
    if (blob[ptr:ptr+4] != struct.pack(">I", station.crc(blob[:ptr]))
            or blob[ptr+4:] != b"\xff" * (-(ptr+4) % SECTOR)):
        raise ValueError("D16 checksum or padding mismatch")
    return bytes(data)


def emblem():
    """Hand-drawn 30 x 36 cartridge badge, split into six Beacon cells."""
    rows = [
        "   111111111   ",
        "  17777777771  ",
        " 1fffffffffff1 ",
        " 1f11111111171 ",
        " 1f1ccccccc171 ",
        " 1f1ceeeedc171 ",
        " 1f1ce11edc171 ",
        " 1f1ce11edc171 ",
        " 1f1ce11edc171 ",
        " 1f1ceeeedc171 ",
        " 1f1ccccccc171 ",
        " 1f11111111171 ",
        " 1f88888888871 ",
        " 1f77777777771 ",
        " 1111111111111 ",
        "  1e1e1e1e1e1  ",
        "  11111111111  ",
        "               ",
    ]
    return [int(rows[y//2][x//2].strip() or "0", 16)
            for oy in (0,18) for ox in (0,10,20)
            for y in range(oy,oy+18) for x in range(ox,ox+10)]


def artwork():
    """Nine 2K x 9 banks. Four carry Vesper tiles, five carry desktop icons.

    The extra bit on two of the tile banks holds the 4,096 monochrome
    font pixels. The system memory holds a restore copy in three stripes.
    """
    def read(name):
        return [int(x,16) for x in (BUILD/(name+".hex")).read_text().split()]
    icons = read("icons")
    tiles = read("tiles")
    if len(icons) != 18432 or any(icons[17280:]) or len(tiles) != 20480 or max(tiles[16384:]) > 1:
        raise ValueError("Unexpected desktop or Vesper patterns")
    icons[17280:18360] = emblem()
    packed = []
    for i in range(2048):
        word = 0
        for bank in range(9):
            src = tiles if bank < 4 else icons
            j = (bank if bank < 4 else bank-4)*4096+2*i
            pair = src[j:j+2] or [0,0]
            glyph = tiles[16384+2*i+bank] if bank < 2 else 0
            word |= (pair[0] | (pair[1]<<4) | (glyph<<8)) << (9*bank)
        packed.append(word)
    return b"".join(struct.pack("<I",(w >> shift) & 0x7ffffff)
                    for shift in (0,27,54) for w in packed)


def system():
    raw = bytearray(swap_words(station.image()[:station.SIZE]))
    raw[:32768] = software.write("beacon", software.desktop())
    patterns = artwork()
    # 28000..2bfff is the live document-save staging area. Keep free.
    if len(patterns)!=0x6000 or any(raw[TABLES:CELLS]):
        raise ValueError("System artwork overlap")
    raw[TABLES:TABLES+len(patterns)] = patterns
    if any(raw[CELLS:0x40000]):
        raise ValueError("Desktop frame store overlaps disc data")
    image = swap_words(raw)
    image += struct.pack(">II",station.MAGIC,station.crc(image))+b"\xff"*(SECTOR-8)
    station.check_image(image)
    return image


def images(path=None):
    resident = system()
    media = Media(path)
    if media.last > PROGRAM or any(media.ram[PROGRAM:]):
        raise ValueError("Cartridge memory overlap")
    program = software.write("game", software.game(media))
    media.ram[PROGRAM:CART_SIZE] = program
    raw = bytes(media.ram[:CART_SIZE])
    cart = pack(raw)
    if unpack(cart) != raw:
        raise ValueError("Cartridge did not round trip")
    return resident, cart


def build(path=None):
    resident, cart = images(path)
    for addr, name, data in [(SYSTEM,"system",resident),(CART,"cart",cart)]:
        (WORK/(name+".bin")).write_bytes(data)
        print(f"{addr:06X}..{addr+len(data)-1:06X}  {len(data):9,} bytes  {sha256(data).hexdigest()}  {name}")
    print(f"{CAPACITY-CART-len(cart):,} bytes free after cartridge. No USB access.")
    return resident, cart


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wad", type=Path)
    build(ap.parse_args().wad)
