"""Bundle our console and debugger as an offline HTML application."""
import json
from genesis.glimmer import compile_file
from genesis.isa import hex_words
from .fpga import ROOT,BUILD
from .build import cartridge


def bundle(directory=None):
    target=directory or BUILD
    target.mkdir(exist_ok=True)
    web=ROOT/"web"
    compiler=ROOT/"compiler"
    forge=compile_file(compiler/"forge.gl")
    (BUILD/"forge.hex").write_text(hex_words(forge.image.words),encoding="ascii",newline="\n")
    toolchain=dict(rom=forge.image.words,
                   sources={p.name:p.read_text(encoding="utf-8") for p in sorted(compiler.glob("*.gl"))},
                   examples={p.name:p.read_text(encoding="utf-8") for p in sorted((ROOT/"examples").glob("*.gl"))})
    content=(web/"index.html").read_text(encoding="utf-8")
    js="\n".join("window."+name+"="+(BUILD/file).read_text(encoding="utf-8")+";"
                 for name,file in [("CARTRIDGE","game.json"),("FABRIC","fabric.json")])
    js+="\nwindow.FORGE="+json.dumps(toolchain,separators=(",",":"))+";"
    (BUILD/"cartridge.js").write_text(js,encoding="utf-8")
    for name in ("style.css","panels.css","studio.css"):
        tag=f'<link rel="stylesheet" href="{name}">'
        content=content.replace(tag,"<style>\n"+(web/name).read_text(encoding="utf-8")+"\n</style>")
    for name in ("../build/cartridge.js","machine.js","raster.js","rewind.js","effects.js","drive.js","probes.js",
                 "timing.js","logic.js","studio.js","app.js"):
        tag=f'<script src="{name}"></script>'
        src=(web/name).read_text(encoding="utf-8").replace("</script",r"<\/script")
        content=content.replace(tag,"<script>\n"+src+"\n</script>")
    file=target/"Genesis.html"
    file.write_text(content,encoding="utf-8")
    print(f"Standalone simulator: {file} ({file.stat().st_size:,} bytes)")
    return file


if __name__=="__main__":
    cartridge()
    bundle()
