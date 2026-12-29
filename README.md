# Project Genesis

**100% vibe coded by Astra 6.3**

I built this to explore the art of the possible. It’s just a bit of fun
and isn’t meant for everyday use.

That said, if you’ve got a Tang Nano 20K and fancy a super limited OS,
a very limited programming language and a [game of DOOM](docs/dock.md), enjoy!

**A 16-bit computer for the Tang Nano 20K, a 720p desktop, a browser workbench and a game written in its own language.**

[Download Genesis 16](https://github.com/daveManDaveDude/16-bit-computer/raw/refs/heads/main/release/Genesis16.zip) · [Beacon 2 guide](docs/desktop.md) · [Play guide](docs/play.md) · [Trace the ship](docs/lab.md) · [Engineering journal](docs/journal.md) · [Hardware and ISA](docs/architecture.md) · [Glimmer](docs/glimmer.md) · [Verification](docs/testing.md)

![Beacon on the G16 with Flight.gl open and D16 beside Calculator](docs/images/resident.png)

## Start with Beacon 2

Extract the ZIP. Open **build/Beacon.html** in a browser to try the desktop
and editor offline. For the D16 tile shown above, [build the combined
simulator with your own game data](docs/dock.md#try-the-combined-simulator).
On a Tang Nano 20K connected by USB and HDMI, choose the launcher that
matches your screen.

* **D16 next to Calculator on the lighthouse desktop**. Run **Keyboard
  and Mouse.cmd**, press **F11** and switch to HDMI. Click **D16** or
  press **F4** to play. **F12** returns to the same desktop. Both programs
  and all files live on the Tang. See [Beacon + D16](docs/dock.md).
* **Lighthouse desktop with Flash at the bottom right**. The Tang has
  booted from its [own disc](docs/flash-disc.md). Run **Keyboard and
  Mouse.cmd** for input only. **Ctrl+S** saves to the Tang.
* **Waiting for the PC system disc** or a running **USB desktop**. Run
  **Keyboard and Mouse.cmd**. It supplies the desktop and PC folder on
  first connection and resumes a running session on later connections.
* **Sundiver title**. Run **Beacon Desktop.cmd** for a fresh desktop in
  temporary SRAM. To boot Beacon at every power-up, follow the
  [one-time installation guide](docs/startup.md).

Keep the PC input window focused, press **F11** and switch to the Tang's
HDMI input.

* Click **Sum.gl** in System disc and press **F5**. Forge compiles the
  editor text on the G16. The answer is **02026** or **07EA** in hex.
* Try **Flight.gl**, change the speed and press **F5**. Use the arrow
  keys to fly and **F8** to return. **F2** enlarges the text for the TV.
* Drag title bars, right-click for the application list or try **Control**
  to change the desktop colours and test the TV speakers.

Beacon uses the board's 8 MiB of SDRAM. Its [window manager](desktop/shell.gl),
[editor](desktop/editor.gl), [accessories](desktop/apps.gl) and [compiler](compiler/forge.gl)
are Glimmer programs. The standalone desktop keeps its files and
preferences in flash. The USB desktop borrows a PC folder and clock.
The simulator uses its own browser storage. Read the [desktop
guide](docs/desktop.md) for file limits, shortcuts and the memory map.

## Play D16

On the **EDFB** desktop, open **Keyboard and Mouse.cmd** and press
**F11** before switching the TV input. Click **D16** beside Calculator or
press **F4**. The first launch takes about six seconds. **F12** returns to
your open desktop. A PC supplies only keyboard and mouse input.

The [resident setup](docs/dock.md) upgrades an existing 55D9 desktop
using the free flash space and keeps your original documents.
For the same launch and return in a browser, drop your own WAD on
**Resident D16.cmd** and choose option 5.

[D16](docs/d16.md) runs all nine maps of DOOM shareware Episode 1 as a
bare-metal G16 cartridge. Supply your own **DOOM1.WAD** from shareware
1.9. The game data stays local. On Windows, use Python 3.11 or later.

* Drag the file onto **D16 Simulator.cmd** to build the offline simulator.
  Try **Watch run** for a recorded route. Open **Inspect** and select
  **Run on NANDs** to watch the gates execute the game at reduced speed.
* Save your work in Beacon and close its controls. Drag the file onto
  **D16 on Tang.cmd** for a temporary USB load. Focus the input window,
  press **F11** and switch to HDMI. Move with **WASD**, turn with the mouse,
  fire with the left button and open doors with the right.
* Use **Keyboard and Mouse.cmd** to reconnect. A power cycle returns to
  the installed system. D16 never writes to flash.

## Start with Sundiver

![Sundiver title rendered by the G16](docs/images/title.png)

Extract the ZIP and open **build/Genesis.html**. Hold **Space** to launch and
fire, steer with the **arrow keys** and press **X** when the Flux meter is full.
**P** pauses, **F** fills the screen, **M** enables effects and **Esc** opens
Beacon OS. The simulator runs offline in a desktop browser. Try **Watch
flight** on a fresh title screen to see the first carrier battle. Press a
game key at any point to take over.
You can also right-click the picture for Beacon, click an app, or hold
the left button to steer and shoot.

The ZIP contains the full source, artwork generators, manuals and tests
alongside two ready-to-play simulators and six FPGA images. Start with
**START HERE.txt** in the extracted folder.

## Play on the Tang Nano 20K

Connect USB and HDMI. If the game is installed, just turn the board on.
For a first try, extract the ZIP and run **Load HDMI Sound.cmd** on
Windows with Python 3.11+ and the stock D2XX driver. The title is quiet.
Tap either user button to launch. Steer with the buttons while the ship
fires automatically. Tap both for Nova. Hold both about one second to
pause or two and a half seconds for Beacon.

| Windows launcher | FPGA image | What you can do |
| --- | --- | --- |
| **Resident D16.cmd** | EDFB | [Add D16 to standalone Beacon](docs/dock.md) once. The Tang can then launch it with **F4** and return with **F12**. |
| **D16 on Tang.cmd** | E863 | Start or resume [D16](docs/d16.md) using your local game data and temporary RAM. |
| **Beacon Desktop.cmd** | 650B | Start the 720p desktop in SRAM with HDMI sound, a PC folder and the on-board compiler. |
| **Load HDMI Sound.cmd** | D863 | Try the game in SRAM at 720p60 with [48 kHz stereo effects](docs/audio.md) through the TV. |
| **Load FPGA.cmd** | BDD7 | Try Workshop in SRAM, with video-only output, a compiler and replaceable cartridges. |
| **Flash Standalone Beacon.cmd** | 55D9 | [Install the local desktop](docs/flash-disc.md). The Tang boots and saves files without a PC. |
| **Flash Beacon.cmd** | 650B | [Install USB Beacon](docs/startup.md). After power-up, run **Keyboard and Mouse.cmd** to supply the PC system disc. |
| **Flash Startup.cmd** | D863 | [Install the TV image](docs/startup.md) to start automatically at power-up. |
| **Copy Tang Files.cmd** | EDFB, 55D9 | Export saved files and preferences to a fresh folder on the PC. |
| **Save Editor Copy.cmd** | EDFB, 55D9, 650B | Recover a text copy from a powered desktop with the input window closed. |
| **Keyboard and Mouse.cmd** | All six | [Connect the controls](docs/input.md) over the existing USB cable. On 650B it also supplies the system disc. |
| **Check Tang USB.cmd** | USB debugger | [Check the USB connection](docs/input.md#if-windows-cannot-find-the-tang) without starting a new session. |

The four-digit IDs are hexadecimal checksums of the FPGA builds. The
board reports this value as USERCODE. D863 and BDD7 run the same Sundiver
and Beacon 1.1 ROM. The Beacon 2 desktops launch it from the dock. Only the explicit
flash or restore commands replace the startup image. They take a verified
local backup first. **Keep USB power connected until verification finishes.**
You can try any temporary build and cycle power to return to the
installed one. The TV build keeps a fixed cartridge.

To use the PC controls, keep **Keyboard and Mouse.cmd** focused and look
at the TV. Press **F11** before changing inputs if you share one screen.
In Sundiver, right-click or press **Esc** for Beacon 1.1, then click **Orbit BASIC** to type.
The separate **FPGA Controller.cmd** provides debugging and optional PC
sound. Close the input windows before programming.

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
| ![Graphical desktop with a mouse pointer](docs/images/pointer.png) | ![G16 running an interpreted program](docs/images/orbit.png) |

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
`python -m tools.board --load` for Workshop. For Beacon 2 use
`python -m tools.beacon --load` for the temporary USB version.
`python -m tools.station` checks the standalone disc offline. Run `python -m tools.desk`
for serial controls, `python -m tools.pad` for debugging or
`python -m tools.flash` for an offline preview of the startup choices.
See [testing](docs/testing.md) for physical replays
and the scope of the equivalence checks.

With Node.js installed, `python -m tools.bootstrap examples/drift.gl` builds
Glimmer with itself, then builds Sundiver, Beacon and the example from the
new compiler. Run `python -m tools.forge_rtl --full` for an independent
bootstrap with the Verilog CPU and a testbench disk.

On an idle Tang running Workshop, `python -m tools.workshop --bootstrap` runs those
two compiler generations and the game build on the physical processor,
compares all three outputs and starts the newly compiled game. This
replaces the current cartridge and resets the game.

## Inside the project

| Directory | Contents |
| --- | --- |
| [genesis](genesis/) | NAND netlists, storage, G16 ISA, emulator, compiler, original artwork and renderers |
| [compiler](compiler/) | Self-hosting Glimmer compiler, G16 runtime and disk protocol |
| [rtl](rtl/) | Independently written Verilog CPU, video, memory system, inputs and board integration |
| [desktop](desktop/) and [firmware](firmware/) | Beacon 2 desktop, file and application services, editor, accessories and loader |
| [software](software/) | Glimmer firmware, operating environment, interpreter and game |
| [web](web/) | Browser CPU and NAND engines, display and interactive debugger |
| [tests](tests/) | Python, Node and Verilog regressions, including deterministic flight recordings |
| [tools](tools/) | Build, proof, packaging, USB transport and real-board replay |

Genesis uses no imported processor, emulator, operating system or compiler
implementation. The FPGA maps logic to LUTs, registers and block RAM. The
clock PLL, DDR serializers, differential buffers and JTAG tap use Gowin
primitives. The digital simulator models ideal Boolean logic and unit gate
delays. It does not simulate analogue electrical behaviour.
