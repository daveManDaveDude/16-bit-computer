"""Build a private, offline simulator from the same local media as the board."""
import argparse
import base64
import json
from pathlib import Path
from .build import HERE, ROOT, WORK, build


def recording(name="hangar"):
    frames=[]
    for line in (HERE/(name+".keys")).read_text(encoding="ascii").splitlines():
        if line and not line.startswith("#"):
            count,key,*turn=map(int,line.split(","))
            if not (0<count<=20000 and 0<=key<65536 and not key & 16384 and
                    len(turn)<=1 and all(-127<=v<=127 for v in turn)):
                raise ValueError(f"Invalid input recording row {line}")
            for i in range(count):
                frames.append((key if frames else key|32768,turn[0] if turn and not i else 0))
    return frames


def bundle(path=None):
    build(path)
    data={
        "machine":(ROOT/"web/machine.js").read_text(encoding="utf-8"),
        "raster":(HERE/"raster.js").read_text(encoding="utf-8"),
        "device":(HERE/"machine.js").read_text(encoding="utf-8"),
        "scope":(HERE/"scope.js").read_text(encoding="utf-8"),
        "application":(HERE/"app.js").read_text(encoding="utf-8"),
        "program":(WORK/"program.json").read_text(encoding="ascii"),
        "fabric":(WORK/"fabric.json").read_text(encoding="ascii"),
        "media":base64.b64encode((WORK/"media.bin").read_bytes()).decode("ascii"),
        "route":json.dumps({n:recording(n) for n in ("hangar","episode")},separators=(",",":")),
    }
    html=(HERE/"index.html").read_text(encoding="utf-8")
    for key,value in data.items():
        token="/*@"+key+"*/"
        if html.count(token)!=1 or "</script" in value.lower():
            raise ValueError(f"Unexpected template content in {key}")
        html=html.replace(token,value)
    dest=WORK/"D16.html"
    dest.write_text(html,encoding="utf-8",newline="\n")
    print("Local simulator at",dest)
    return dest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wad",nargs="?",type=Path)
    try:
        bundle(p.parse_args().wad)
    except (OSError,ValueError) as exc:
        raise SystemExit(f"D16. {exc}")
