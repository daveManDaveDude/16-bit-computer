"""Link the two Glimmer programs for the shared machine, leaving both standalone ROMs alone."""
import json
import struct

from d16.build import Cartridge, HERE
from genesis.glimmer import Parser, compile_file, lex
from tools.fpga import ROOT
from . import F4, WORK


def edit(text, old, new):
    """A hook must still have one unambiguous location in the standalone source."""
    if text.count(old) != 1:
        raise ValueError("Check the integration hook for " + repr(old))
    return text.replace(old, new)


def desktop():
    """The ninth tile works like Sundiver. The OS retains ownership of its work RAM."""
    target = WORK / "desktop"
    target.mkdir(exist_ok=True, parents=True)
    for path in sorted((ROOT/"desktop").glob("*.gl")):
        src = path.read_text(encoding="utf-8")
        if path.name == "system.gl":
            src = edit(src, "caption[9]", "caption[10]")
        if path.name == "shell.gl":
            src = edit(src, "dock[8], names[8]", "dock[9], names[9]")
            src = edit(src, "nitems[4] = 8", """nitems[4] = 9
  dock[8] = 9
  caption[9] = "D16"
  names[8] = "D16" """.rstrip())
            src = edit(src, "if id = game", "if (id = game) | (id = 9)")
            src = edit(src, "task = 3", "task = 3+(id = 9)")
            src = edit(src, "(mx < 105)", "(mx < 118)")
            src = edit(src, "elseif key = 20", f"elseif key = {F4}\n    launch(9)\n  elseif key = 20")
        if path.name == "main.gl":
            src = edit(src, "for i = 0 to 7", "for i = 0 to 8")
            src = edit(src, "icon(x+5,toolbar,c,i)", "icon(x+5,toolbar,c,i+((i = 8)<<3))")
            src = edit(src, """  fill(106,toolbar,1,3,0xa800+13)
  icon(110,toolbar,ink,12)
  label(115,toolbar,ink,"Beacon 2")""", """  fill(118,toolbar,1,3,0xa800+13)
  label(120,toolbar,ink,"Beacon")""")
            src = src.replace("label(115,toolbar+1", "label(120,toolbar+1")
            src = edit(src, "elseif hover >= 0", """elseif hover = 8
    label(2,39,amber,"D16   /   F4 to play    F12 to return to Beacon")
  elseif hover >= 0""")
            src = edit(src, "elseif task = 1", """elseif task = 4
      label(46,18,ink,"Loading D16 from Tang flash...")
    elseif task = 1""")
            src = edit(src, "F1 Help   F2 Text   F5 Run   F6 Build   F12 Return",
                       "F1 Help  F2 Text  F4 D16  F5 Run  F6 Build  F12 Back")
        if path.name == "compiler.gl":
            src = edit(src, "  elseif reboot = 2", """  elseif reboot = 4
    if port(14)
      notify("D16 cartridge failed its flash check")
    else
      notify("Back in Beacon")
    end
  elseif reboot = 2""")
        (target/path.name).write_text(src, encoding="utf-8", newline="\n")
    return compile_file(target/"main.gl")


def game(media):
    """A normal HALT hands the cartridge back to the supervisor, including from its menu."""
    def sources():
        for path in sorted(HERE.glob("*.gl")):
            src = path.read_text(encoding="utf-8")
            if path.name == "game.gl":
                src = edit(src, "        if command=1", """        if command=5
            halt()
        elseif command=1""")
            if path.name == "interface.gl":
                src = edit(src, "        if menurow\n", """        if menurow=3
            halt()
        elseif menurow
""")
                # Enter on a level or skill starts it. The last row becomes Exit.
                src = edit(src, "centred(pic_m_ngame,120)", 'textline("BACK TO BEACON",103,122)')
                src = edit(src, 'textline("ARROWS TO CHANGE    ENTER TO SELECT",37,160)',
                           'textline("ENTER SELECTS    F12 QUITS TO BEACON",29,160)')
            yield from lex(src, path.name)
    return Cartridge(media).compile(Parser(sources()).parse())


def write(name, result):
    raw = struct.pack("<16384H", *result.image.padded())
    (WORK/(name+".bin")).write_bytes(raw)
    (WORK/(name+".json")).write_text(json.dumps(dict(
        rom=result.image.words, symbols=result.symbols, labels=result.image.labels, used=result.used),
        separators=(",", ":")), encoding="ascii")
    print(f"{name}   {len(result.image.words):,} ROM words, {result.used:,} local words")
    return raw
