"""Make a private offline simulator from the two resident volumes. No USB access."""
import argparse
from base64 import b64encode
import json
from pathlib import Path

from tools.fpga import BUILD, ROOT
from . import F4, WORK, board, media
from .software import edit


def bundle(wad=None):
    if not (BUILD/"beacon-os.json").exists():
        board.hardware()  # restore the public build tables from a clean checkout
    _,cart=media.images(wad)
    def read(path):
        return (ROOT/path).read_text(encoding="utf-8")
    data=json.loads(read(BUILD/"beacon-os.json"))
    data.update(json.loads(read(WORK/"beacon.json")))
    data["art"]["icons"].extend(media.emblem())
    data["slot"]=dict(key=F4,rom=json.loads(read(WORK/"game.json")))
    image=b64encode(media.unpack(cart)).decode("ascii")
    sources=[
        "window.BEACON="+json.dumps(data,separators=(",",":"))+";",
        "window.FABRIC="+read(BUILD/"fabric.json")+";",
        f'BEACON.slot.image=Uint8Array.from(atob("{image}"),x=>x.charCodeAt(0));'
    ]
    for name in ("web/machine","web/effects","web/beacon","web/volume","web/screen",
                 "d16/raster","d16/machine","dock/machine","dock/input","web/desktop"):
        src=read(name+".js")
        if name=="web/volume":
            src=edit(src,"genesis16.beacon2.disc","genesis16.beacon2.resident")
            src=edit(src,"Beacon.html#","Beacon-D16.html#")
        sources.append(src)
    page=edit(read("web/beacon.html"),"Beacon 2 ·","Beacon + D16 ·")
    page=edit(page,"F1 for help.","F1 for help. F4 for D16. Click the game to capture the mouse.")
    script="\n".join(sources).replace("</script",r"<\/script")
    path=WORK/"Beacon-D16.html"
    path.write_text(edit(page,"<!-- machine -->","<script>\n"+script+"\n</script>"),
                    encoding="utf-8",newline="\n")
    print(f"{path} ({path.stat().st_size:,} bytes). Private simulation only. Keep this file local.")
    return path


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wad",type=Path)
    bundle(ap.parse_args().wad)
