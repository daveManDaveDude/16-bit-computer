# Verification and reproduction

Run commands from the checkout root. The suite assumes Python 3.11+, Node
20+ and an OSS CAD Suite containing Icarus Verilog, Yosys, nextpnr with
Himbaechel and gowin_pack. The pinned Windows download script verifies its
archive digest. Other platforms can use a native suite via PATH or YOSYSHQ_ROOT.

```sh
python -m tools.verify
python -m tools.fpga genesis --seed 2
python -m tools.fpga genesis-audio --seed 2
python -m tools.pack
```

The first three steps can also be run as `python -m tools.verify --route`.
Add `--full` to run the two-generation compiler bootstrap and game build on
the Python and RTL processors as well as the JavaScript instruction engine.
The suite does not program a connected board. The package command checks
every synthesis input against the manifest created by that build and compares
the simulator ROM with the hardware initialization words. It reads back
every compressed member. Use `python -m tools.gallery` to render captured
frames from the recordings and `python -m tools.serve` for local development
on 127.0.0.1 port 7616. The game needs no server when bundled.

## What agrees

| Test | Check |
| --- | --- |
| [Core](../tests/test_core.py) | Directed and seeded programs plus boot, launch and a third frame of the compiled game run through the Python ISA, NAND circuit and Icarus RTL. Compare every retirement, address and relevant effect including stalled SHOW. |
| [Storage](../tests/test_cells.py) | Truth tables, non-overlapping phases, unit-delay feedback, all 4096 RAM addresses, raster boundaries and button debounce. |
| [Compiler](../tests/test_glimmer.py) | Calls, array access, recursion, flow control, unsigned arithmetic, edge cases and diagnostics. |
| [Forge](../tests/test_forge.py) | Rebuild the compiler twice, then build the game. Compare Glimmer ROM words, symbols, data boundaries and work allocation against the Python seed. Include mutual recursion, diagnostics, cyclic includes and 144 seeded expressions. |
| [Forge RTL](../tests/forge_tb.v) | Compile the minimal sprite on the Verilog CPU. In full mode the RTL executes both generations and builds Beacon with Sundiver. Check all words, RAM usage, data boundaries, token counts and exact retirement counts against the Python processor. |
| [Workshop](../tests/workshop_tb.vh) | Repeat through the actual synchronous program memory, loader and disk cache. Check word-for-word upload, normal INPUT/OUT, stale IDs, corrupted transfers and dirty writeback. Full mode exercises evictions over the complete bootstrap. |
| [Video](../tests/test_video.py) | Compare all 57,600 logical samples from the NAND and reference renderers, then 921,600 active RTL pixels per frame for two scenes. Validate sync timing, clipping, mirroring, doubling and scan digest. |
| [Sound](../tests/test_audio.py) | Check 106,496 NAND voice updates, 35,000 mixed stereo samples and 72,000 audio packet characters. Decode three 720p game frames, including control intervals, 4,500 packets, clock continuity, start markers and 2,400 audio frames. |
| [Link](../tests/test_links.py) | Decode all 65,536 ordered byte pairs, check control codes, running bias and NAND symbols against RTL. Exercise all UART bytes and framing faults. |
| [Workbench](../tests/simulator.js) | Compare JS gate and instruction execution, RAM, stacks, live probes, delayed events and breakpoint handling. |
| [Rewind](../tests/rewind.js) | Restore checkpoints across three engines and ring wrap. Trace every drawing word in a flight frame, same-value RAM writes and partial frames. Check branch, mute and halt behaviour. |
| [Endurance](../tools/endurance.py) | Compare browser engines on every instruction, then both and RTL against the Python processor at every SHOW. |
| [Desktop](../tests/desktop.js) | Feed staggered button gestures and keyboard characters. Verify task changes, a suspended game, BASIC programs, diagnostics, editing and worst-case display list length. |
| [Game](../tests/gameplay.js) | A deterministic pilot reads the same state as the debugger. Only key masks change the game. Clear the first carrier and measure objects, instruction load and bonuses. |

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

## Formal boundary

`python -m tools.prove` generates a Verilog comparison circuit from the NAND
netlist. It instantiates the independently written G16 RTL and asks Yosys
SAT for a counterexample across one enabled, accepted phase-2 retirement
of a nonhalted processor. Register values, instruction bits, operands and
memory responses are arbitrary two-state inputs. It checks next PC, A, X,
SP, RP, halt and the address and effect signals.

That result does not prove the memories or their initial contents, the fetch
pipeline, stalled swaps, the PLL, asynchronous electrical timing or the game
as a whole. Sequential tests and measurements exercise those other paths.
The browser draws a bounded neighbourhood of a selected gate with feedback
shown as repeated wire IDs. One delay unit is a simulation convention.
Register pins settle before a fetched instruction, followed by memory
operands. Each phase starts at zero. Delays represent NAND depth and
reconverging paths in this circuit. They cannot predict routed FPGA
propagation times. The test includes a pulse with identical initial and
final values and checks that events from different phases stay separate.
Dedicated FPGA resources such as the PLL and OSER10 are physical primitives.

## Physical tests

For a read-only extended scan use `python -m tools.workshop --check`.
The two-pattern echo test also runs before cartridge replacement. On a
loaded board, `python -m tools.workshop --bootstrap` rebuilds Forge and
the game on the physical G16. Follow with `python -m tools.device_test`
without --load to verify the actual output of that compilation.

**These commands reset the game.** Close the FPGA Controller first. Use an
idle Tang Nano 20K and the normal Windows D2XX driver. The full verification
build creates the two JSON traces. Then run the following command to load
the matching SRAM image and perform all device checks.

```sh
python -m tools.device_test --load
```

The development flag `--load-audio` tests an experimental transmitter
that lost sync on HDMI 2. It checks the mixer output and sample counter. See
[the audio guide](audio.md) for receiver tests and limits.

On Windows, `python -m tests.controller_check` runs an opt-in test of the
actual controller window with a simulated board and silent audio buffers.
It checks all eight output handles, a retrigger, event-counter rollover,
mute, re-enable and shutdown. It needs an available PC playback device.
The ordinary test suite compares the PCM data without opening a device.

The test first compares 1,000 individual retirements and each RAM write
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
