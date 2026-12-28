# Verification and reproduction

Run commands from the checkout root. The suite assumes Python 3.11+, Node
20+ and an OSS CAD Suite containing Icarus Verilog, Yosys, nextpnr with
Himbaechel and gowin_pack. The pinned Windows download script verifies its
archive digest. Other platforms can use a native suite via PATH or YOSYSHQ_ROOT.

```sh
python -m tools.verify
python -m tools.fpga genesis --seed 2
python -m tools.fpga genesis-audio --seed 2
python -m tools.fpga beacon --seed 2
python -m tools.fpga station --seed 2
python -m d16.rtl --seed 2
python -m tools.pack
```

The first six steps can also be run as `python -m tools.verify --route`.
Add `--full` to run the two-generation compiler bootstrap and game build on
the Python and RTL processors as well as the JavaScript instruction engine.
The suite does not program a connected board. The package command checks
every synthesis input against the manifest created by that build and compares
the simulator ROM with the hardware initialization words. It recompiles
the game, checks the artwork, demo and local document links, then reads
back every compressed member. The ZIP includes the source tree and five FPGA
images with their build manifests. D863 passed an HDMI 2 cold start with
picture and effects. BDD7 has build and simulation coverage. 650B passed
an HDMI 2 cold start with the system disc prompt, followed by a steady
desktop and moving pointer after starting **Keyboard and Mouse.cmd**.
55D9 boots from its own SPI system disc. E863 passed a temporary SRAM
load and play test with 720p60 sound on HDMI 2. See the [standalone tests](#standalone-desktop),
[USB desktop checks](#physical-desktop-check) and the separate full-board
digital receiver below. Use `python -m tools.gallery` to render captured
frames from the recordings and `python -m tools.serve` for local development
on 127.0.0.1 port 7616. The game needs no server when bundled.

## Optional D16 cartridge

The generic circuit and unit tests build without game data. With the
[local shareware file](d16.md), run `python -m d16.verify --episode` on
Linux. Add `--wsl Ubuntu-24.04` on this Windows setup. Use
`--software` to run without the CAD tools. The checks cover the game,
NAND execution, recorded controls, ray intersections, frame store,
SDRAM, serial reports, HDMI data and sound. This suite never opens USB.
The [board replay](d16.md#testing-on-a-tang) is a separate, interactive test.

For longer runs, generate the episode with `node d16/playtest.js --episode`
then run `node d16/gates.js --episode` to compare the NAND processor and ISA
at every frame. The independent receiver test is
`python -m d16.check --audio --mode compact --recording episode`.
Each of these runs can take hours. The two command lines exercise different
parts of the machine. They can run while the Tang is in use.

## Resident cartridge

Follow [the resident tests](dock.md#reproduce-the-tests) to boot both
programs on one simulated Tang and to repeat the launch on real hardware.
The two-launch run checks the SPI transaction count, compiled program,
dirty edit, undo, D16 pixels and game RAM, both exit paths and return
to Sundiver. The fault run flips one bit on the serial flash bus and
requires an intact desktop. The rebuild case verifies the transition
back to synthesized stereo sound and a cache miss after Forge. Run
`node dock/gates.js` after creating the vectors to compare both ROMs
on 5,175 NANDs against the instruction interpreter, through selection,
HALT and the restored editor. The `--save-test` option on `dock.check`
permits only the expected simulated document sectors to be programmed
and checks their commit header against the data read back. Unit tests
use synthetic data without USB. The depth test feeds the same invented
walls to the reference interpreter and the synthesized design's Verilog
sources. Display rays resolve distances within one integer unit and
game queries retain their integer order. The optional
`python -m dock.graphics --wsl Ubuntu-24.04 --episode` checks all
638,668,800 indexed pixels against the reference with your own local
media. On hardware, `python -m dock.signal
--quiet --opening` samples both the indexed image and the 720p scanout
with D16 idle at the start. The independent reference comes from
`python -m dock.check --vectors`.

## What agrees

| Test | Check |
| --- | --- |
| [Core](../tests/test_core.py) | Directed and seeded programs plus boot, launch and a third frame of the compiled game run through the Python ISA, NAND circuit and Icarus RTL. Compare every retirement, address and relevant effect including stalled SHOW. |
| [Storage](../tests/test_cells.py) | Truth tables, non-overlapping phases, unit-delay feedback, all 4096 RAM addresses, raster boundaries and button debounce. |
| [Read buses](../tests/columns.js) | Sweep all 20,544 RAM, ROM and stack addresses. Check each bit position, one-hot selection, address wrap and timing reconstruction on the diagnostic read circuit. |
| [Compiler](../tests/test_glimmer.py) | Calls, array access, recursion, flow control, unsigned arithmetic, edge cases and diagnostics. |
| [Forge](../tests/test_forge.py) | Rebuild the compiler twice, then build the game. Compare Glimmer ROM words, symbols, data boundaries and work allocation against the Python seed. Include mutual recursion, diagnostics, cyclic includes and 144 seeded expressions. |
| [Forge RTL](../tests/forge_tb.v) | Compile the minimal sprite on the Verilog CPU. In full mode the RTL executes both generations and builds Beacon with Sundiver. Check all words, RAM usage, data boundaries, token counts and exact retirement counts against the Python processor. |
| [Workshop](../tests/workshop_tb.vh) | Repeat through the actual synchronous program memory, loader and disk cache. Check word-for-word upload, normal INPUT/OUT, stale IDs, corrupted transfers and dirty writeback. Full mode exercises evictions over the complete bootstrap. |
| [Video](../tests/test_video.py) | Compare all 57,600 logical samples from the NAND and reference renderers, then 921,600 active RTL pixels per frame for two scenes. Validate sync timing, clipping, mirroring, doubling and scan digest. |
| [Command line](../tests/test_cli.py) | Assemble and disassemble, compare gate and ISA PNGs, preserve the colour mode of the last visible page after HALT and protect the input file. |
| [Digital receiver](../tools/scanout.py) | Optional full-rate Verilog scanout. Check the CPU before every retirement and decode the three video lanes through active and blanking intervals. |
| [Sound](../tests/test_audio.py) | Check 106,496 NAND voice updates, 35,000 mixed stereo samples and 72,000 audio packet characters. Decode three 720p game frames, including control intervals, 2,306 packets, clock continuity, start markers and 2,400 audio frames. Check ten blanking profiles and the 2,700-refresh timeout. |
| [HDMI loader](../tests/test_hdmi.py) | Exercise the real command sequence against a simulated scan register, including an absent peripheral, a rejected mode, loss of lock and fallback. Match the physical silent-title signatures against the independent sender. |
| [Link](../tests/test_links.py) | Decode all 65,536 ordered byte pairs, check control codes, running bias and NAND symbols against RTL. Exercise all UART bytes and framing faults. |
| [Serial input](../tests/test_desk.py) | Encode all 57,600 positions, test SLIP, bad CRC, overflow, stale controls and typing. Drive a BASIC exercise through the UART RX pin on [the Verilog top](../tests/desk_system_tb.v). Compare every display object, sampled input, frame cost and result with Python. Replay the same input words in the JS ISA and NAND engines. |
| [Pointer](../tests/pointer.js) | Check app selection, click position, paging, moving while typing, steering, suspension, resume, rewind and display list limits. |
| [Startup flash](../tests/test_flash.py) | Simulate the cable and SPI flash. Exercise slow boot, mismatched identity, protection, failed backup, readback errors, unchanged sectors, preservation of adjacent data and restoration. No USB access. |
| [Standalone storage](../tests/test_station.py) | Check system image formatting, CRC, slot rollover, interrupted installation, recovery with a damaged boot image, stable live exports, boot-only rollback, page bounds, input-only mode and rejection of PC mounts. |
| [Workbench](../tests/simulator.js) | Compare JS gate and instruction execution, RAM, stacks, live probes, delayed events and breakpoint handling. |
| [Rewind](../tests/rewind.js) | Restore checkpoints across three engines and ring wrap. Trace every drawing word in a flight frame, same-value RAM writes and partial frames. Check branch, mute and halt behaviour. |
| [Endurance](../tools/endurance.py) | Compare browser engines on every instruction, then both and RTL against the Python processor at every SHOW. |
| [Desktop](../tests/desktop.js) | Feed staggered button gestures and keyboard characters. Verify task changes, a suspended game, BASIC programs, diagnostics, editing and worst-case display list length. |
| [Game](../tests/gameplay.js) | A deterministic pilot reads the same state as the debugger. Only key masks change the game. Clear the first carrier and measure objects, instruction load and bonuses. |

## Beacon 2 desktop

A fresh checkout needs `python -m tools.web` first. From the release you
can open either HTML file directly. To regenerate the desktop and run only
its checks, use these commands.

```sh
python -m tools.desktop
python -m unittest tests.test_beacon
python -m tools.beacon_rtl --timed
python -m tools.gallery --beacon
```

* [Input-only desktop tests](../tests/beacon.js) run Glimmer on the G16.
  They compare 1,250 edits with independent strings, check undo, selection,
  search, line limits, local disc conflicts and named virtual discs, build
  multi-file programs, stop a loop without SHOW and rebuild all eight
  desktop sources with Forge. NAND and delayed NAND execution also compare
  against the instruction engine through the loader, mount, F2 and a click.
* [System comparison](../tests/beacon_system_tb.v) uses [ISA vectors](../tests/beacon_cpu.js)
  and variable memory and display latency. It checks PC, instruction, A,
  X, SP, RP and task at every retirement, the complete text page and local
  memory on each swap, then all 8 MiB of SDRAM. The sequence builds and
  runs a program that accesses the last word and immediately reads the
  ordinary input port. This bench abstracts SDRAM service time.
* [SDRAM tests](../tests/sdram_tb.v) drive an independent [pin model](../tests/sdr_chip.v)
  with the real controller. They cover all four banks, masked writes,
  refresh, a shortened startup sweep, scratch clear and a deliberate bit
  fault. The [host bench](../tests/host_tb.v) covers the mount ranges,
  readback, clock timeout and stale save tickets. [Input](../tests/beacon_io_tb.v)
  covers escaping, bad frames, a quick click, FIFO capacity, cancellation
  and the 300 ms watchdog with a smaller timeout parameter.
* [Desktop pixel tests](../tests/desktop_tb.v) compare every pixel of four
  720p fields, including the large editor, a different palette and the
  pointer at an edge. The backgrounds are fetched from the SDRAM chip
  model with the 27 to 74.25 MHz clock ratio.
* [Full board and digital HDMI](../tests/beacon_scanout.v) connects the
  production Beacon top to the chip model. The only substitutions are
  the clock source, the hard TAP boundary and the output pads. The
  [receiver](../tests/beacon_link.cpp) runs a full cold RAM sweep,
  mounts through ER1 or directly from a simulated NOR chip, sends 8N1 serial reports and checks the
  parallel inputs of all four serializers. It validates TMDS polarity,
  the digital picture signature, control and guard intervals, packet
  contents and PCM. Thirteen complete pictures must agree with independent
  [browser renders](../tests/beacon_link.js) including the build result,
  moving sprite, Sundiver and return. It cannot assess cable quality,
  clock skew at the pads or a particular TV's tolerance.

The full board check is optional. It needs Verilator, make and a C++
compiler. Run `python -m tools.beacon_link` on Linux. With the pinned
Windows tools and the Ubuntu WSL build environment, use
`python -m tools.beacon_link --wsl Ubuntu-24.04`. This test never opens
the physical USB channels.

### Standalone desktop

The [SPI bench](../tests/station_tb.v) uses an independent
[pin model](../tests/nor.v) in `python -m tools.beacon_rtl`. The full
transfer compares every one of 98,304 SDRAM writes. A second run shortens
only the system region to test a bad chip ID, corrupt system, protected
flash, failure of write enable, interrupted save, failed program, user
settings and recovery of an older file. It fills every slot with documents
from zero to 8,159 characters, wraps the generation number from 65,535 to
zero, overwrites the RAM copies and restarts. It checks every restored
character and the discarded padding. The PC recovery code then reads
the same NOR bytes independently. The debugger can read but cannot
mount or overwrite a disc. Re-run just these checks with
`python -c "from tools.beacon_rtl import verify_station; verify_station()"`.

The [flash monitor](../tests/station_check.vh) in `python -m tools.prove`
checks the SPI command boundary by temporal induction. From the RTL's
initial state, for arbitrary input requests, reset and flash replies,
each new transaction must use an allowed opcode. A page program or
sector erase requires a mounted disc, the inactive copy of slot 0–8,
an allowed sector within that copy and correct address alignment. The
monitor tracks chip select through multiword transfers so that arbitrary
document data cannot be mistaken for a new command. Three separate
fault injections in build copies must give counterexamples for writes
to the boot area, system disc and active copy. This covers command
selection in digital logic. The SPI pin bench checks the wire protocol
and hardware tests check the actual chip.

Use `python -m tools.beacon_link --station --wsl Ubuntu-24.04` for the
standalone digital video receiver on Windows. On Linux omit the WSL
arguments. This separate C++ SPI model requires the correct JEDEC query,
a single sequential system read and all 18 document and preference header
reads. Any host command or SPI write fails this particular replay. The
clock in the independent Glimmer reference remains disconnected. In
addition to the thirteen scene comparisons, the boot picture digest
must match the measured `8352994C` in the JavaScript desktop test. This
release passed 264 scans, 243,302,400 active pixels, 202,928 packets and
211,200 stereo sample frames.

**Optional hardware check.** Once the [local desktop](flash-disc.md)
is installed, power the Tang without either launcher and look for
**Flash** on the dock. Start **Keyboard and Mouse.cmd**, click Sum.gl,
press F5 and check 02026. Change 26 to 27, save, wait for **Saved to Disc**
and turn on large text. Give preferences three seconds. Close the input
window, restart, reconnect and verify large text and 02027. Restore the
example and preference, then repeat. Use **Copy Tang Files.cmd** to check
the saved contents independently of the editor. This test changes the
board's local copies. Back up any important work first.

### Checking the HDMI routes

The prebuilt FPGA images work without synthesis tools. For a source
rebuild, Yosys needs a scratch directory without spaces or `#`. On
Windows the builder tries a short alias for the same directory and
checks that both paths identify it. If no usable alias or temporary
directory exists, set `TEMP` to a writable folder with a simple name.

Timing and the pixel digest can pass on a layout that a TV cannot display.
The [placement script](../scripts/beacon-clocks.py) fixes the input buffer
and PLL. The [HDMI routing script](../scripts/beacon_hdmi.py) reserves
the shared serializer reset path and the parallel inputs of all three
data lanes. The sites and connections were taken from the earlier B550
desktop. Each output lookup table and its register are placed together.
The script checks the two direct paths from the right PLL into the
bottom high-speed clock network against nextpnr's device database.
The initial placement and routing are saved in `build/beacon-layout.json`
or `build/station-layout.json`.
The builder replaces just the fast clock feed in that layout, preserving
the pixel clock assignment and the data paths. An unrecognised input
route stops the build. The final files are `build/beacon-routed.json`
and `build/station-routed.json`.
The [builder](../tools/fpga.py) checks the routed netlist before packing.
Changing a signal in the encoder can change the packing, so the check
also follows the four serializer clock inputs and their shared reset
back to the driver. A real TV check still matters after changing layouts.

### Physical desktop check

**Save work first.** Close both PC input windows. With the Tang connected,
`python -m tools.beacon_test --sram --self-host` replaces the volatile
session several times. It uses disposable folders for all test edits.
It then mounts the regular folder on a fresh desktop. The check needs
Python, Node, D2XX and a built image. No flash operations are used.
The test checks the image, media, simulator and destination folder
before the first upload. Only after loading a test image does it
schedule the final reload. A preflight failure leaves the live session
alone.

The test compares the native supervisor binary word for word, checks all
six silent HDMI blanking signatures and three RGB signatures with the
clock fixed at 17:28, exercises Find,
Go to Line, hex navigation, edit, save, reopen, reconnect, diagnostics,
heap boundaries, a program with no SHOW, the control panel, cartridge
and sound event registers. Confirm the final picture and audible chime
on a TV. A passing digital test alone has missed an unsuitable clock
route on this board.

## Endurance replay

`python -m tools.verify --endurance` runs the entire replay. The default
suite takes six frames from each recording as a quick regression. With
the build and recordings already present, run `python -m tools.endurance`
alone. It writes about 36 MB of big-endian test vectors under build/.

The two input recordings also drive the physical board. The Python
reference checks each recorded frame and emits complete expected memory
images. [Node](../tests/endurance.js) checks register values, control
effects, write addresses and stored data against the NAND engine after
each instruction. [Icarus](../tests/endurance_tb.v) runs the production
CPU and memory with a ready display consumer. Compare every drawing word
and every SFX event in order, frame costs, all 4,096 RAM words, 32 operand
slots, 32 return slots and the next fetch at each frame. The full test
covers 617 desktop and BASIC frames and 3,180 flight frames. On every
frame the browser NAND renderer and the instruction engine's renderer
also compare the winning object, pen, RGB565 value and expanded colour
at every logical pixel. RTL video timing and the physical USB probe have
separate tests.

The browser's **Watch flight** uses [the same recording](../examples/flight.keys).
The first line identifies the unpadded ROM by the SHA-256 digest of its
little-endian words. Each following line has 60 hex digits, one controller
mask per frame. The bundle offers the demo only for the corresponding ROM.
The gameplay test regenerates all 3,180 masks and compares the recording
byte for byte after normalizing line endings. After deliberately changing
the game, review the playtest and use `node tests/gameplay.js --record`
followed by `python -m tools.web` to make an updated demo.

### Testing every delay

```sh
python -m tools.verify --endurance --full --timed 4
```

The ordinary NAND, ISA and Verilog runs start at reset and run continuously.
The additional `--timed` pass runs the same instructions using an event queue.
The test makes the instant CPU evaluator throw if the timed CPU calls it.
It compares **every settled wire** with a separate instantaneous circuit
on each instruction, then checks the architectural state and display as above.

With `--timed` alone, one extra worker runs from reset. With `--timed 4`,
each recording is split into four contiguous ranges. The later ranges
initialize from Python state at the previous frame boundary, including the
preceding SHOW signal levels. Transitions count changed CPU inputs and
gate outputs, excluding the separate storage and peripheral circuits.
Each phase starts with a simultaneous input change at zero. Its settling
time is the number of subsequent delay groups before quiescence.
For a short test reuse the generated inputs with
`python -m tools.endurance --limit 6 --timed`.

## Digital video receiver

Run the regular verification suite first to build the ROM and create the
two input recordings. This additional test needs Verilator 5, GNU make,
g++ and Python 3. On Windows the pinned OSS CAD Suite supplies Verilator.
The second command uses an existing WSL distribution for the C++ build
and receiver. Use the command appropriate to your system.

```sh
python -m tools.scanout --full
python -m tools.scanout --wsl Ubuntu-24.04 --full
python -m tools.scanout --wsl Ubuntu-24.04 --audio --full
```

Add `--audio` to check the HDMI game build. Omit `--full` to run just
the first six frames of each recording. The
[test wrapper](../tests/scanout.v) joins the production CPU, synchronous
memory, two-page mailbox, display, raster and selected encoder. The
simulated clocks have four system rising edges per eleven pixel rising
edges. The CPU can only publish a page through the normal vertical
blanking handshake. All 1,237,500 pixel clocks per frame run, including
the last six clocks in the video-only pipeline or seven with HDMI sound.

A [separate process](../tests/scanout.js) sends the ISA registers, opcode
and write address before every instruction, and all 57,600 logical NAND
RGB565 pixels with each SHOW. The [receiver](../tests/scanout.cpp)
recovers the eight-bit components directly from the received ten-bit
symbols. It checks transition count, running disparity, sync, channel
order, bit expansion, all 16 physical copies of each logical pixel, and
the completed scan hash. Negative tests alter an accumulator bit and the
last pixel of a frame. The receiver must reject both. The test checks the
parallel pins of all four serializers including their reset inputs and the
clock lane pattern. It cannot measure cable or TV behaviour.

With `--audio` the test requires automatic mode 8E at startup and sends
no selection command. A separate [audio receiver](../tests/hdmi_receiver.hpp)
decodes guard bands, TERC4 symbols, packet headers and subpackets. It checks
all BCH residues, channel flags, parity, clock stamps and InfoFrames. The
expected stereo stream comes from the retired SFX commands, timed against
the pixel clock and mixed with [browser voice tables](../tests/effects.js).
Two additional negative controls alter one audio data bit and one expected
PCM value. The complete recordings cover 2,918,627 packets and 3,037,600
stereo samples. See the [sound guide](audio.md) for the physical checks.

## Formal boundary

`python -m tools.prove` generates a Verilog comparison circuit from the NAND
netlist. It instantiates the independently written G16 RTL and asks Yosys
SAT for a counterexample across one enabled, accepted phase-2 retirement
of a nonhalted processor. Register values, instruction bits, operands and
memory responses are arbitrary two-state inputs. It checks next PC, A, X,
SP, RP, halt and the address and effect signals.

A second [read-only monitor](../tests/phase_check.vh) observes an arbitrary
CPU clock edge. It checks fetch and operand addresses, instruction and
stack reads, state changes, reset, disabled retirement, halted states,
SHOW backpressure and effects. After mapping the two stacks to registers,
the proof removes memory initialization constraints. An arbitrary watched
index covers all 32 slots of both stacks, including untouched words.
Negative controls inject an always-zero operand read, an incorrect CALL
return address and a premature SHOW in disposable copies of the RTL.
The solver must find a counterexample for each one.

The proofs assume two-state signals and arbitrary memory responses. They
leave external RAM and ROM contents, the video handshake across clocks,
PLL, electrical timing and the behaviour of the whole game to separate tests.
The browser draws a bounded neighbourhood of a selected gate with feedback
shown as repeated wire IDs. One delay unit is a simulation convention.
Register pins settle before a fetched instruction, followed by memory
operands. Each phase starts at zero. Delays represent NAND depth and
reconverging paths in this circuit. They cannot predict routed FPGA
propagation times. The test includes a pulse with identical initial and
final values and checks that events from different phases stay separate.
Dedicated FPGA resources such as the PLL and OSER10 are physical primitives.

## Physical tests

On the BDD7 Workshop build, use `python -m tools.workshop --check` for
a read-only extended scan.
The two-pattern echo test also runs before cartridge replacement. On a
loaded board, `python -m tools.workshop --bootstrap` rebuilds Forge and
the game on the physical G16. Follow with `python -m tools.device_test`
without --load to verify the actual output of that compilation.

**These commands reset the game.** Close both input windows first. Use an
idle Tang Nano 20K and the normal Windows D2XX driver. The full verification
build creates the two JSON traces. Then run the following command to load
the matching SRAM image and perform all device checks.

```sh
python -m tools.device_test --load
```

For the D863 fixed-cartridge build use `python -m tools.device_test --load-audio`
instead. This verifies the TV profile and checks the mixer output
and sample counter before replay. See [the audio guide](audio.md) for
checks that leave the game running.

On Windows, `python -m tests.controller_check` runs an opt-in test of the
actual controller window with a simulated board and silent audio buffers.
It checks all eight output handles, a retrigger, event-counter rollover,
mute, re-enable and shutdown. It needs an available PC playback device.
The ordinary test suite compares the PCM data without opening a device.

The device test first compares 1,000 individual retirements and each RAM write
against the Python CPU. It then drives the desktop and game traces over
the Gowin user scan register. Each frame checks PC, registers, stack
pointers, next instruction, retirement counts, input, object count, error
flags and rolling display-list hash. It also samples named RAM locations.
A completed RGB565 scan hash follows one refresh later. A delayed PC read
may see the same page a second time. The last page is checked explicitly.
These 16-bit hashes are compact diagnostics and can collide. The RTL pixel
tests compare values directly.

Other entry points include `python -m tools.board` for read-only status,
`python -m tools.replay --desktop` and `python -m tools.replay` for individual
recordings on a loaded board at the title. Each scripted replay resets back
to the title in a finally block. USB and on-board buttons are combined, so
avoid pressing the buttons during a recording. The [engineering journal](journal.md)
records physical results and failures seen during development.

## Input and startup checks

Run `python -m tests.desk_check` on Windows for a hidden Tk window with
simulated events and a memory sink. It exercises key and mouse bindings,
Num Lock, the full screen toggle, release on focus loss and shutdown.
Use `python -m tools.desk --check` to send a neutral report to the
connected board. The [input walkthrough](input.md#try-a-calculation)
tests the application on the actual TV.

The UART test also writes `build/desk-uart.frames` for the NAND
comparison. To replay this release's 53 serial frames with every CPU
wire checked after propagation, run
`node tests/endurance.js desk-uart 53 1183774 0 53` after the suite.
The UART decoder itself is exercised in RTL. The NAND replay starts
with the KEYS and INPUT words observed at each swap.

Run `python -m tools.flash` to check the packaged images offline.
With a matching backup, `python -m tests.test_flash path/to/startup.bin`
uses its bytes and the verified TV image in a simulated install and restore.
Append `--profile beacon` for USB Beacon, `--profile workshop` for Workshop
or `--profile station` for standalone startup and media staging. The latter
preserves the local disc on a boot-only restore. This test never opens USB. The
[startup instructions](startup.md) describe the opt-in hardware procedure.

The physical D863 and 650B installations each passed a full 8 MiB
readback. For 650B the automatic restart reported DONE and USERCODE
650B, the RAM test passed, and all six silent HDMI signatures matched.
After pulling and reconnecting USB power the TV showed the Beacon
prompt. Running **Keyboard and Mouse.cmd** alone mounted all five system
images and the PC folder, and the TV showed a steady desktop with a
working pointer. Restoring the saved D863 backup after installing 650B
was tested in simulation only. All 8 MiB matched the original.

The physical 55D9 installation used an already staged system disc.
The installer changed 219 boot sectors and verified all 8 MiB, including
the saved document and preferences. Automatic restart reported DONE
and USERCODE 55D9. All six idle HDMI signatures, the initial picture
digest, four documents and preferences matched without a PC mount.
After a physical power cycle, the TV showed the steady lighthouse
desktop with **Flash** before opening a PC launcher. The same idle
checks passed. **Keyboard and Mouse.cmd** started in input-only mode.
The saved files were independently readable with the input window open.
Moving the pointer and running Sum.gl with F5 on HDMI 2 returned 02026.
A repeat through the Tk bindings and physical UART also returned 02026.
The five program words read from SDRAM matched the reference compiler.
