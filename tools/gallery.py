"""Publish exact display-list captures from the input-only regression runs."""
import argparse
import json
import struct
import subprocess
import zlib
from genesis.art import assets
from genesis.video import png, render
from .fpga import BUILD, ROOT


def gallery(publish=False):
    art = assets()
    target = ROOT/"docs"/"images" if publish else BUILD
    target.mkdir(exist_ok=True)
    for name in ("scenes","apps","pointer"):
        scenes = json.loads((BUILD/(name+".json")).read_text(encoding="utf-8"))
        for key,(mode,commands) in scenes.items():
            pixels = render(art,commands,mode)
            print(f"{key:10} {len(commands)//2:3} objects, {len(set(pixels))} distinct colours")
            png(target/(key+".png"),pixels,zoom=3 if publish else 2)


def beacon(publish=False):
    """Lossless RGBA frames from the actual browser scanout, with a fixed clock."""
    target = ROOT/"docs"/"images" if publish else BUILD
    target.mkdir(exist_ok=True)
    subprocess.run(["node","tests/beacon.js","--screens"],cwd=ROOT,check=True)
    def chunk(kind,payload):
        return (struct.pack(">I",len(payload))+kind+payload+
                struct.pack(">I",zlib.crc32(kind+payload)))
    header=struct.pack(">2I5B",1280,720,8,6,0,0,0)
    for key,name in (("desktop","desktop"),("large","desk-large"),
                     ("lagoon","desk-control"),("forge","desk-forge"),
                     ("monitor","desk-memory")):
        pixels=(BUILD/("beacon-"+key+".rgba")).read_bytes()
        if len(pixels)!=1280*720*4:
            raise ValueError(f"Short scanout for {key}")
        raw=b"".join(b"\0"+pixels[i:i+5120] for i in range(0,len(pixels),5120))
        png_bytes=(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
                   chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b""))
        (target/(name+".png")).write_bytes(png_bytes)
        print(f"{name:12}  1280 x 720, {len(png_bytes):,} bytes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish",action="store_true",help="write documentation captures under docs/images")
    ap.add_argument("--beacon",action="store_true",help="capture the 720p desktop and accessories")
    args=ap.parse_args()
    (beacon if args.beacon else gallery)(args.publish)
