"""Publish exact display-list captures from the input-only regression runs."""
import argparse
import json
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish",action="store_true",help="write documentation captures under docs/images")
    gallery(ap.parse_args().publish)
