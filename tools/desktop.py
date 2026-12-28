"""Build the Beacon 2 program, graphics and offline desktop simulator."""
import hashlib
import json

from genesis.beacon_art import desktop_art
from genesis.glimmer import compile_file
from genesis.isa import hex_words
from .fpga import BUILD, ROOT


def examples():
    return {name:(ROOT/"examples"/name).read_text(encoding="ascii")
            for name in ("Flight.gl","Sum.gl","drift.gl","Notes.txt")}


MOUNT_FILES=("beacon","forge","program","sky","wallpaper")
MEDIA_FILES=MOUNT_FILES+("loader","face","icons","pens-hd","coast","pointer","tiles","raster","pens")


def media():
    return {name:hashlib.sha256((BUILD/(name+".hex")).read_bytes()).hexdigest()
            for name in MEDIA_FILES}


def check_media():
    manifest=json.loads((BUILD/"disc.json").read_text(encoding="ascii"))
    if media()!=manifest:
        raise ValueError("System disc differs from the desktop build. Run python -m tools.desktop.")


def desktop():
    BUILD.mkdir(exist_ok=True)
    loader=compile_file(ROOT/"firmware/loader.gl")
    (BUILD/"loader.hex").write_text(hex_words(loader.image.padded()),encoding="ascii",newline="\n")
    local=compile_file(ROOT/"firmware/station.gl")
    (BUILD/"station-loader.hex").write_text(hex_words(local.image.padded()),encoding="ascii",newline="\n")
    program=compile_file(ROOT/"desktop/main.gl")
    art=desktop_art()
    (BUILD/"beacon.hex").write_text(hex_words(program.image.padded()),encoding="ascii",newline="\n")
    for key,depth,digits in (("face",2048,2),("icons",18432,1),("pens",64,6),
                             ("coast",64,6),("wallpaper",57600,1),("pointer",512,1)):
        values=art[key]
        assert len(values)<=depth
        path=BUILD/("pens-hd.hex" if key=="pens" else key+".hex")
        path.write_text("".join(f"{c:0{digits}x}\n" for c in values+[0]*(depth-len(values))),
                                       encoding="ascii",newline="\n")
    data=dict(rom=program.image.words,symbols=program.symbols,used=program.used,
              art=art,files=examples(),forge=compile_file(ROOT/"compiler/forge.gl").image.words)
    data["boot"]=loader.image.words
    game=json.loads((BUILD/"game.json").read_text(encoding="utf-8"))
    data["game"]={key:game[key] for key in ("rom","art")}
    if len(data["forge"])>8192 or len(compile_file(ROOT/"software/boot.gl").image.words)>8192:
        raise ValueError("Forge and the cartridge each have 8,192 words on the system disc")
    (BUILD/"forge.hex").write_text(hex_words(data["forge"]),encoding="ascii",newline="\n")
    (BUILD/"disc.json").write_text(json.dumps(media(),indent=2)+"\n",encoding="ascii",newline="\n")
    (BUILD/"beacon-os.json").write_text(json.dumps(data,separators=(",",":")),encoding="ascii")
    print(f"Beacon 2: {len(program.image.words)}/16384 ROM words, {program.used}/4096 local words")
    return data


def bundle(data=None):
    if not data:
        data=desktop()
    sources=["window.BEACON="+json.dumps(data,separators=(",",":"))+";",
             "window.FABRIC="+(BUILD/"fabric.json").read_text(encoding="utf-8")+";"]
    web=ROOT/"web"
    for file in ("machine.js","effects.js","beacon.js","volume.js","screen.js","desktop.js"):
        sources.append((web/file).read_text(encoding="utf-8"))
    script="\n".join(sources).replace("</script",r"<\/script")
    html=(web/"beacon.html").read_text(encoding="utf-8")
    target=BUILD/"Beacon.html"
    target.write_text(html.replace("<!-- machine -->","<script>\n"+script+"\n</script>"),
                      encoding="utf-8",newline="\n")
    print(f"Beacon desktop: {target} ({target.stat().st_size:,} bytes)")
    return target


if __name__=="__main__":
    from .build import cartridge
    cartridge()
    bundle()
