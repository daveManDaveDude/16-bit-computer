# Forge · Glimmer written in Glimmer

## Build from the Beacon 2 desktop

Open **build/Beacon.html** or start **Beacon Desktop.cmd** on the Tang.
Choose a file, then press **F6** to build or **F5** to build and run.
Forge uses the active editor buffer as its entry file. The remaining
mounted files are available to `include` under their exact names.
Diagnostics identify the source and line. The compiled program can
occupy all 16,384 G16 instruction words. Press **F8** to stop a program
and restore the session. See the [desktop guide](desktop.md).

The same 5,517-word Forge image runs on this computer and in Workshop.
Beacon 2 uses an on-board SDRAM workspace. The PC supplies the initial
media, then the supervisor stages source and the hardware maps Forge's
page requests directly to SDRAM. The G16 compiles and launches the
binary without sending source to a PC compiler.

## Make a cartridge

Open **build/Genesis.html** and choose **Studio**. The editor pauses the
running machine. Choose **Drift demo**, change the speed on line 2 and press
**Ctrl + Enter**. Fly with the arrow keys. Open **Source**, choose a line
number and run to its breakpoint. Step with F10. **Studio → Play original**
restores Sundiver. Returning to Machine without building resumes a running
session and leaves a paused session paused.

For a new program, select **New program** and try the following loop.

```vb
proc main()
  while 1
    put((ticks() & 255) + 24)
    put(336)
    show()
  end
end
```

The first word puts tile zero at X = 24 through 279. The second places it
at Y = 80 in palette one. SHOW hands the list to Vesper. Change 336 to 376
to move the flight path down 40 pixels.

Choose **Sundiver + Beacon** for the whole operating environment and game.
Use the file selector to move between modules. The entry point stays boot.gl.
Open .gl can import several files together. The entry is boot.gl, main.gl,
forge.gl or the first selected file, in that order. Builds and drafts stay in
the current tab. **Save .gl** saves the current file. Save every changed file
before closing the tab. **Save ROM** exports the last successful build as
lower-case hexadecimal, one word per line. See the [language guide](glimmer.md)
for syntax and the [display reference](architecture.md) for the word format.

## Compile on the Tang Nano 20K

The Windows package contains a prebuilt Forge ROM, all of its Glimmer
source and the game sources. Close both input windows, run **Load FPGA.cmd**
for the BDD7 Workshop image, then use **Load Cartridge.cmd**. The D863
HDMI sound image has a fixed cartridge. Choose a .gl file to compile on the Tang, or
choose a Studio .hex file to run a finished cartridge. The physical build
has 8,192 program words and 4,096 work words. The graphics memories stay
in place. Changing cartridges clears work RAM, scores and game state.

From a terminal in the extracted directory or source checkout, the following
commands check the link, run the sprite demo, build its ROM to a new file
while restoring Sundiver, and run the full self-hosting experiment.

```sh
python -m tools.workshop --check
python -m tools.workshop examples/hello.gl
python -m tools.workshop examples/hello.gl --output demo.hex --build-only
python -m tools.workshop --bootstrap
```

The last command loads the compiler into the board's program memory.
The Tang compiles its Glimmer source twice, using generation 1 as the
compiler for generation 2. That second generation builds the game and OS.
Outputs are saved as build/chip.stage1.hex, build/chip.stage2.hex and
build/chip.boot.hex. The host compares the generated code to the bundled
seed and game, then reads the uploaded game back from RAM before starting
it. Expect the picture to stay still during compilation. The PC handles
the disk, transfer and comparison. No host compiler, Node.js or FPGA
development tools are needed for this test in the extracted package.

Studio supplies source-level error messages. The board can instead report
the source file, line number and a numeric Forge diagnostic. A failed
compilation triggers a reload of the original game. If the link is
interrupted, run **Load FPGA.cmd** to reconfigure temporary SRAM.

## Reproduce the compiler

In Studio choose **Forge compiler** and click **Check compiler**. A second
simulated G16 runs the bundled seed. The resulting ROM runs again on the same
sources with a new, empty work area. The editor compares every ROM word
with the previous generation and the seed. Editing the compiler can legitimately
produce a new fixed point, so the editor reports those two comparisons separately.

From the [source checkout](https://github.com/daveManDaveDude/16-bit-computer)
the same experiment can be run without a browser.

```sh
python -m tools.bootstrap examples/drift.gl
node tools/native.js build/forge.stage2.hex software/boot.gl build/from-forge.hex
python -m tools.forge_rtl --full
```

The Python implementation in genesis/glimmer.py compiles compiler/forge.gl
via assembly to create the seed. The browser and Node instruction engines run
that seed to emit stage 1. Stage 1 emits stage 2. Stage 2 emits the game and
OS. The bootstrap checks the binary, RAM footprint, data boundary and symbol
addresses against the Python compiler. Debugger line records can differ for
implicit returns, branch fixups and the second word of LIT.

The last command uses Icarus Verilog. It executes the compiler on rtl/cpu.v
with synchronous program and work memories. The testbench receives only the
ROM and source disk. Each new compiler ROM becomes the next ROM under test.
The Python instruction machine executes the same jobs independently. Both
must halt with matching generated words, token counts and instruction counts.
The default verification suite uses a tiny sprite here to keep test time short.

## How it works

* scan.gl loads the vocabulary, expands includes once, interns spellings
  with open addressing and emits token, file, line and operand streams.
* symbols.gl assigns RAM, records procedure signatures and closes the call
  graph to find recursive procedures. tree.gl parses one expression at a time
  with precedence climbing and constant folding.
* blocks.gl lowers structured control flow. Forward jumps to a common label
  are linked through their own unpatched words. code.gl emits G16 machine
  words, folds small immediate offsets and lowers power-of-two arithmetic.
  runtime.gl emits the arithmetic helpers needed by the program.
* String data follows code. Relocation resolves literal addresses and calls.
  Symbol and line tables are separate from the cartridge.

The G16 has 4,096 data words. Forge uses a word-addressed disk for compiler
tables and source. Each disk transfer uses OUT(page), OUT(offset), then INPUT
for a read or OUT(value) for a write. The disk supplies plain words and has
no parser or code generator. Storage begins at zero for each compilation.

| Page | Words |
| --- | --- |
| 0 | File count at zero and 128-word name records starting at offset 128 |
| 1–31 | Read-only source pages, entry in page 1, LF line endings, zero terminator |
| 32–54 | Name heap, tokens, constants, call graph, procedures and relocation tables |
| 64–191 | Global and per-procedure locations and sizes |
| 200–207 | Output ROM, fixups, source mappings and symbol table |
| 255 | ROM length, RAM use, error, source ID, line, token count, token, position, code length and symbol count |

The native profile uses one directory with at most 31 files, each at most
65,533 characters. Use exact filenames in includes and ASCII identifiers.
Strings hold one-byte characters. Names and strings stop at 127 characters.
There are up to 3,072 interned spellings, a 64K-word name heap, 32,760
tokens, 127 procedures, 31 levels of nested blocks and 127 expression nodes
per statement. Parser and code generator depth are bounded at 23. The two
32-entry CPU stacks still apply. Native builds in Studio stop at 100 million
instructions. Normal cartridges can address up to 16,384 ROM words, with
physical capacity set by the chosen FPGA build.
