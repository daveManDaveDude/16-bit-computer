"""Reference scanline compositor and PNG output for the G16 display list."""
from pathlib import Path
import struct
import zlib

from .scenery import W, H, unpack


def png(path, image, width=W, height=H, zoom=1):
    """Write integer-scaled RGB565 console pixels to a standard RGB PNG."""
    def chunk(name, payload):
        return (struct.pack(">I",len(payload)) + name + payload
                + struct.pack(">I",zlib.crc32(name+payload)))
    if len(image) != width*height:
        raise ValueError("unexpected image size")
    header = struct.pack(">2I5B",width*zoom,height*zoom,8,2,0,0,0)
    rows = bytearray()
    for y in range(height):
        row = b"".join(bytes(unpack(c))*zoom for c in image[y*width:(y+1)*width])
        rows.extend((b"\0"+row)*zoom)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",header)
                           + chunk(b"IDAT",zlib.compress(rows,9)) + chunk(b"IEND",b""))


def background(indices, colours, mode=0):
    result = []
    for i, index in enumerate(indices):
        c = colours[(i//(W*4))*16 + index]
        if mode & 2:
            c = ((c & 31) << 11) | (c & 0x7e0) | (c >> 11)
        if mode & 1:
            c = (c>>1) & 0x7bef
        result.append(c)
    return result


def render(assets, words, mode=0):
    frame = background(assets["sky"],assets["raster"],mode)
    patterns = assets["tiles"]
    palette = assets["pens"]
    for i in range(0,min(510,len(words)-1),2):
        pos, attr = words[i:i+2]
        x,y = pos & 511, attr & 255
        tile, ink = pos>>9, (attr>>8)&15
        rect = attr & 0x8000
        double = 2 if attr & 0x4000 and not rect else 1
        size = 8 if tile>=64 else 16
        width = tile+1 if rect else size*double
        height = ((attr>>12)&7)+1 if rect else width
        for dy in range(height):
            row = (y+dy) & 255
            if row >= H: continue
            v = dy//double
            if attr & 0x2000: v = size-1-v
            for dx in range(width):
                col = (x+dx) & 511
                if col >= W: continue
                if rect:
                    pixel = ink
                else:
                    u = dx//double
                    if attr & 0x1000: u = size-1-u
                    if tile>=64:
                        pixel = ink if patterns[16384+(tile-64)*64+v*8+u] else 0
                    else:
                        index = patterns[tile*256+v*16+u]
                        pixel = 16*ink+index if index else 0
                if pixel:
                    frame[row*W+col] = palette[pixel]
    return frame
