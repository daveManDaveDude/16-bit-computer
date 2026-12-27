# Project Genesis

**A 16-bit computer for the Tang Nano 20K, a browser workbench and a game written in its own language.**

[Download Genesis 16](https://github.com/daveManDaveDude/16-bit-computer/raw/refs/heads/main/release/Genesis16.zip) · [Play guide](docs/play.md) · [Trace the ship](docs/lab.md) · [Engineering journal](docs/journal.md) · [Hardware and ISA](docs/architecture.md) · [Glimmer](docs/glimmer.md) · [Verification](docs/testing.md)

![Sundiver title rendered by the G16](docs/images/title.png)

Extract the ZIP and open **build/Genesis.html**. Hold **Space** to launch and
fire, steer with the **arrow keys** and press **X** when the Flux meter is full.
**P** pauses, **F** fills the screen, **M** enables effects and **Esc** opens
Beacon OS. The simulator runs offline in a desktop browser. Try **Watch
flight** on a fresh title screen to see the first carrier battle. Press a
game key at any point to take over.

The ZIP contains the full source, artwork generators, manuals and tests
alongside the ready-to-play simulator and both FPGA images. Start with
**START HERE.txt** in the extracted folder.

## Play on the Tang Nano 20K

Connect USB and HDMI. Extract the current ZIP and run **Load HDMI Sound.cmd**
on Windows with Python 3.11+ and the stock D2XX driver. The title is quiet.
Tap either user button to launch. Steer with the buttons while the ship
fires automatically. Tap both for Nova. Hold both about one second to
pause or two and a half seconds for Beacon.

| Windows launcher | FPGA image | What you can do |
| --- | --- | --- |
| **Load HDMI Sound.cmd** | 19F8 | Play the built-in game at 720p60 with [48 kHz stereo effects](docs/audio.md) through the TV. |
| **Load FPGA.cmd** | A2E9 | Use video-only output, compile Glimmer on the board and swap cartridges. |

Both run the same Sundiver and Beacon ROM. The TV build dedicates the board
to its built-in cartridge. Both use volatile SRAM. Reload after power loss.
**FPGA Controller.cmd** adds PC keys and debugging to either build. Leave PC
sound muted when listening through HDMI. Close the controller before loading.

**The Tang can compile its own compiler.** Run **Load FPGA.cmd** for the
Workshop hardware and drop a Glimmer file such as **examples/drift.gl** onto
**Load Cartridge.cmd**. Forge runs on the board with the PC supplying a
word disk over USB. Drop a Studio .hex file there to load it directly.
Return to the game with TV sound using **Load HDMI Sound.cmd**. See [Forge](docs/forge.md)
for the physical self-build and the 8,192-word cartridge limit.

## Sundiver

An original arcade shooter set over the Basin. Break formations, chase a
courier, catch falling energy, chain kills and survive the carrier waves.
The [game](software/sundiver.gl), [flight rules](software/flight.gl) and
[fleet](software/fleet.gl) run from the very same G16 ROM in the browser
and on the FPGA. All graphics come from a software-generated display list.

| Nova | Carrier |
| --- | --- |
| ![Nova active](docs/images/nova.png) | ![Fight against a carrier](docs/images/carrier.png) |
| **Beacon OS** | **[Orbit BASIC](docs/orbit.md)** |
| ![Graphical desktop](docs/images/beacon.png) | ![G16 running an interpreted program](docs/images/orbit.png) |

## Take it apart

* **Machine** has a live system bus. Select Display, choose Probe a pixel and
  click the screen. Follow the object, colour and video lane at that position.
  Open **Audio → Inspect a voice** to listen to an effect, pick a sample
  and examine its waveform, arithmetic and HDMI packet.
* **Logic** lets you navigate two-input NAND gates in the CPU and peripherals.
  Try a sum bit, the carry chain, a RAM latch or a TMDS output. Drag the
  timing graph to freeze a sample. **Find pulse** jumps to a wire that
  switches twice in one phase. **Timed NAND** propagates every instruction
  through the CPU and clocked storage with one delay per gate.
* **Rewind** keeps 600 recent frames. [Follow a ship](docs/lab.md) from its
  pixels back to the instruction that drew it, then look up the caller in
  Glimmer. **Latest** returns to the present. Run from the past to try a
  different move.
* **Source** links Glimmer lines to disassembly, the call stack and breakpoints.
  F5 freezes or resumes, F7 or F10 steps once and F8 runs to the next page flip.
* **Memory** opens named variables, work RAM, stacks, program, pattern and sky
  ROMs, display lists, palettes and rendered pixels. Trace a write to the
  latches, follow a read through every decoder stage or take a pixel back
  to its colour mixer.
* **Studio** lets you edit and build a cartridge on a second simulated G16.
  Try Drift, then edit the full game. The [Forge compiler](docs/forge.md)
  is written in Glimmer. Select **Forge compiler → Check compiler** to
  rebuild it twice and compare the results in your browser.
* **Beacon** hosts a launcher, suspended game, guide, RAM monitor and Orbit
  BASIC interpreter. Type RUN and press Enter inside Orbit to start its example.

## Build from source

Python 3.11 or newer with the standard library suffices for the cartridge,
emulator, assembler and browser bundle. Run these commands at the repository root.

```sh
python -m tools.web
python -m genesis run examples/sum.asm --gates
python -m genesis compile examples/hello.gl -o build/hello.hex
python -m genesis dis build/hello.hex
python -m genesis run software/boot.gl --frames 3 --keys 0,4,6 --png build/flight.png
```

For the verification suite add Node.js 20+ and OSS CAD Suite. On Windows,
`powershell -File scripts/setup-cad.ps1` downloads and checks the pinned
Windows x64 suite under .tools. On other hosts use a suitable installation
on PATH or set YOSYSHQ_ROOT. Tools include Icarus Verilog, Yosys, nextpnr
with Himbaechel support and Apicula.

```sh
python -m tools.verify --route
python -m tools.pack
```

Add `--endurance` to verify every frame of the 74-million-instruction
desktop and game recordings through the simulators and Verilog. Add
`--timed 4` for four additional workers checking NAND propagation on
every instruction. For a headless gate render use
`python -m genesis run software/boot.gl --gates --png build/title.png`.
An optional [full video check](docs/testing.md#digital-video-receiver)
uses Verilator to recover every pixel from the three encoded video lanes.
Add `--audio` to that receiver test to compare HDMI packets and every
stereo sample against the game commands and browser sound generator.
The verification build leaves the board untouched. To configure volatile SRAM
on Windows run `python -m tools.board --load-audio` for TV play or
`python -m tools.board --load` for Workshop. For the controller use
`python -m tools.pad`. See [testing](docs/testing.md) for physical replays
and the scope of the equivalence checks.

With Node.js installed, `python -m tools.bootstrap examples/drift.gl` builds
Glimmer with itself, then builds Sundiver, Beacon and the example from the
new compiler. Run `python -m tools.forge_rtl --full` for an independent
bootstrap with the Verilog CPU and a testbench disk.

On a loaded, idle Tang, `python -m tools.workshop --bootstrap` runs those
two compiler generations and the game build on the physical processor,
compares all three outputs and starts the newly compiled game. This
replaces the current cartridge and resets the game.

## Inside the project

| Directory | Contents |
| --- | --- |
| [genesis](genesis/) | NAND netlists, storage, G16 ISA, emulator, compiler, original artwork and renderers |
| [compiler](compiler/) | Self-hosting Glimmer compiler, G16 runtime and disk protocol |
| [rtl](rtl/) | Independently written Verilog CPU, video, memory system, inputs and board integration |
| [software](software/) | Glimmer firmware, operating environment, interpreter and game |
| [web](web/) | Browser CPU and NAND engines, display and interactive debugger |
| [tests](tests/) | Python, Node and Verilog regressions, including deterministic flight recordings |
| [tools](tools/) | Build, proof, packaging, USB transport and real-board replay |

Genesis uses no imported processor, emulator, operating system or compiler
implementation. The FPGA maps logic to LUTs, registers and block RAM. The
clock PLL, DDR serializers, differential buffers and JTAG tap use Gowin
primitives. The digital simulator models ideal Boolean logic and unit gate
delays. It does not simulate analogue electrical behaviour.
