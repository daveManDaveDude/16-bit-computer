"""Bundle our console and debugger as an offline HTML application."""
import hashlib
import json
from genesis.glimmer import compile_file
from genesis.isa import hex_words
from .fpga import ROOT,BUILD
from .build import cartridge

STYLES=("style.css","panels.css","studio.css")
SCRIPTS=("machine.js","raster.js","rewind.js","effects.js","drive.js","probes.js",
         "timing.js","logic.js","studio.js","pointer.js","app.js")


def flight():
    """Only offer the recorded buttons with the unmodified game they came from."""
    digest, *lines = (ROOT / "examples/flight.keys").read_text(encoding="ascii").split()
    words = json.loads((BUILD / "game.json").read_text(encoding="utf-8"))["rom"]
    if digest != hashlib.sha256(b"".join(n.to_bytes(2, "little") for n in words)).hexdigest():
        return ""
    masks = "".join(lines)
    if not masks.startswith("0") or len(masks)>65535 or any(k not in "0123456789abcdef" for k in masks):
        raise ValueError("Invalid demo in examples/flight.keys")
    return masks


def bundle(directory=None, *, release_files=None):
    target=directory or BUILD
    target.mkdir(exist_ok=True)
    web=ROOT/"web"
    compiler=ROOT/"compiler"
    forge=compile_file(compiler/"forge.gl")
    (BUILD/"forge.hex").write_text(hex_words(forge.image.words),encoding="ascii",newline="\n")
    def include(path):
        return release_files is None or path.relative_to(ROOT).as_posix() in release_files
    toolchain=dict(rom=forge.image.words,
                   sources={p.name:p.read_text(encoding="utf-8") for p in sorted(compiler.glob("*.gl")) if include(p)},
                   examples={p.name:p.read_text(encoding="utf-8") for p in sorted((ROOT/"examples").glob("*.gl")) if include(p)})
    content=(web/"index.html").read_text(encoding="utf-8")
    game=(BUILD/"game.json").read_text(encoding="utf-8")
    if release_files is not None:
        # Leave local scratch programs outside the portable archive,
        # including the source listing inside the HTML.
        manifest=json.loads(game)
        manifest["sources"]={k:v for k,v in manifest["sources"].items() if "software/"+k in release_files}
        game=json.dumps(manifest,separators=(",",":"))
    js="window.CARTRIDGE="+game+";\nwindow.FABRIC="+(BUILD/"fabric.json").read_text(encoding="utf-8")+";"
    js+="\nwindow.FORGE="+json.dumps(toolchain,separators=(",",":"))+";"
    js+="\nwindow.FLIGHT="+json.dumps(flight())+";"
    (BUILD/"cartridge.js").write_text(js,encoding="utf-8")
    for name in STYLES:
        tag=f'<link rel="stylesheet" href="{name}">'
        content=content.replace(tag,"<style>\n"+(web/name).read_text(encoding="utf-8")+"\n</style>")
    for name in ("../build/cartridge.js",*SCRIPTS):
        tag=f'<script src="{name}"></script>'
        src=(web/name).read_text(encoding="utf-8").replace("</script",r"<\/script")
        content=content.replace(tag,"<script>\n"+src+"\n</script>")
    if '<script src=' in content or '<link rel="stylesheet"' in content:
        raise ValueError("An external script or stylesheet is missing from the offline simulator")
    file=target/"Genesis.html"
    file.write_text(content,encoding="utf-8")
    print(f"Standalone simulator: {file} ({file.stat().st_size:,} bytes)")
    return file


if __name__=="__main__":
    from .desktop import bundle as desktop_bundle
    cartridge()
    bundle()
    desktop_bundle()
