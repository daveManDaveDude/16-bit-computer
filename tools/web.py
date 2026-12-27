"""Bundle our console and debugger as an offline HTML application."""
from .fpga import ROOT,BUILD
from .build import cartridge


def bundle(directory=None):
    target=directory or BUILD
    target.mkdir(exist_ok=True)
    web=ROOT/"web"
    content=(web/"index.html").read_text(encoding="utf-8")
    js="\n".join("window."+name+"="+(BUILD/file).read_text(encoding="utf-8")+";"
                 for name,file in [("CARTRIDGE","game.json"),("FABRIC","fabric.json")])
    (BUILD/"cartridge.js").write_text(js,encoding="utf-8")
    for name in ("style.css","panels.css"):
        tag=f'<link rel="stylesheet" href="{name}">'
        content=content.replace(tag,"<style>\n"+(web/name).read_text(encoding="utf-8")+"\n</style>")
    for name in ("../build/cartridge.js","machine.js","probes.js","logic.js","app.js"):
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
