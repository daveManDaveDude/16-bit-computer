# G16 hardware reference

## Machine model

The G16 counts **words**. PC is 14 bits. A and X are 16 bits. SP and RP
are five-bit next-free pointers into independent 32-entry operand and
return stacks. Arithmetic wraps. Binary operators pop the left operand
and use A as the right. Comparisons produce exactly 0 or 1 in A. There
are no flags or interrupts. Branches observe A. All pointers wrap at their
width. Code must balance stack use. A soft reset zeros the pointers, so
old slots are unreachable to well-formed programs.

The physical ROM is sized to the next power of two. Reads beyond it within
the 16K-word space produce HALT. Work RAM is 4,096 words. Boot scrubs RAM
before the first fetch. The FPGA fetches, selects a synchronous operand and
retires on three 27 MHz clocks. SHOW can stretch retirement until the video
mailbox acknowledges. This gives at most 150,000 ordinary instructions per
60 Hz frame. KEYS captures at the preceding swap. TICKS counts swaps, not
free-running video refreshes.

## Instruction encoding

Numbers in the first column are hexadecimal. The assembler accepts labels,
decimal, hex, binary and signed constants. A semicolon in assembly starts a
comment. JZ operands denote absolute destinations in assembly. The encoder
converts them to relative offsets from the following word.

| Encoding | Mnemonic | Effect |
| --- | --- | --- |
| 1nnn | LDI | A ← zero-extended n |
| 2nnn / 3nnn | LD / ST | Load A from RAM[n] or store A there |
| 4nnn / 5nnn | LDX / STX | As above, address (X+n) modulo 4096 |
| 6nnn | ADDI | Add signed 12-bit n to A |
| 7nnn | JZ | Add signed n to next PC if A is zero |
| 8xxx–Bxxx | JMP | PC ← low 14 bits |
| Cxxx–Fxxx | CALL | Push next PC onto return stack, then jump |
| 0000 / 0001 / 0002 | NOP / HALT / SHOW | No effect, stop, or present the back page |
| 0003 / 0004 | PUSH / POP | Push A, or pop into A |
| 0005 / 0006 / 0007 | TAX / TXA / RET | X ← A, A ← X, or pop PC from return stack |
| 0008–000A | NEG INV NOT | Negate, complement, or test A for zero |
| 000B / 000C | KEYS / TICKS | Load input mask or frame counter |
| 000D | READ | A ← ROM[A mod 16384] |
| 000E / 000F | PUT / SFX | Append A to the display list or send an effect code |
| 0010–0014 | ADD SUB AND OR XOR | Binary arithmetic or bitwise logic |
| 0015 / 0016 | SHL / SHR | Logical shift left or right by low four bits of A |
| 0017–001C | EQ NE LT LE GT GE | Equality and signed relations |
| 001D / 001E / 001F | ULT / UGT / SAR | Unsigned relations or arithmetic right shift |
| 0020 | LIT | A ← following word, consumes two words |
| 0021 / 0022 | INPUT / OUT | Read auxiliary word or latch A on output port |
| 0023–0025 | JMPA INCX DECX | Jump through A, increment X or decrement X |

Reserved system words retire as NOP. HALT leaves PC on the next word.
The G16 has no privileged mode. Beacon is a small cooperative operating
environment with a firmware ABI. Apps share one address space and yield by
publishing a display list. Switching tasks preserves the suspended game's data.

## Vesper graphics

The CPU issues two PUTs per object, followed by SHOW. The hardware draws at
most 255 objects, in list order. Later nontransparent pixels win. X positions
wrap modulo 512 and Y modulo 256. The visible area is 320 × 180, so negative
positions clip at the top and left. An odd or oversized list sets a sticky
producer error. A late scanline sets a separate overrun flag.

| Bits | First word | Second word |
| --- | --- | --- |
| 0–7 | Low eight X bits | Y |
| 8 | High X bit | Low ink bit |
| 9–11 | Low tile bits | Remaining ink bits |
| 12–14 | Next tile bits | Flip X, flip Y, double both axes |
| 15 | High tile bit | Solid span selector |

Tiles 0–63 are 16 × 16, with 4-bit pixels and a palette bank in ink.
Tiles 64–127 are 8 × 8 single-colour glyphs. A zero texel is transparent.
A span repurposes the seven tile bits as width minus one, and the three
flip/scale bits as height minus one. Spans and glyphs use a direct 4-bit pen.
Pen zero is transparent. Background pixels use a separate 4-bit sky ROM
with a fresh 16-pen palette every four logical rows. Colours are RGB565.
OUT bit 0 halves background intensity and bit 1 swaps red and blue.
Bit 8 advertises the Orbit terminal to the host.

The FPGA draws the next logical line while scanning the current one four
times. A pair of line buffers and a two-page command mailbox avoid a large
framebuffer. The display takes ownership only at the start of vertical
blank. Producer and consumer hold page data stable across a two-stage
request/acknowledgement synchronizer. Each new logical line has 6,600
pixel clocks for clearing, fetching and drawing objects.

## Input and debug port

KEYS bits 0–6 mean left, right, fire, Flux, pause, desk and physical-button
mode. Two synchronized user buttons are debounced for 65,536 oscillator
cycles. The host can OR in a key mask over ER1. INPUT carries a seven-bit
character with a toggling strobe in bit 7 so repeated letters are distinct.

Beacon 1.1 also accepts [USB serial reports](input.md#input-report-version-1).
KEYS bit 7 is the left mouse button. Compute the one-based pixel number as
`(KEYS >> 8) | (INPUT & 0xFF00)`. Zero is absent. Subtract one and take
the remainder and quotient by 320 for X and Y. The two halves latch on
the same swap. Mask INPUT to its low byte before checking a text event.
OUT bit 8 suppresses game-only shortcuts and enables the 16-character FIFO.
The serial receiver resets in disk mode so disk data remains independent.
The serial link is implemented in [serial.v](../rtl/serial.v) and the
pointer logic in [Glimmer firmware](../software/bios.gl).

SFX values 1–8 denote blaster, shield, explosion, damage, wave, Nova,
pickup and game over. The browser and the D863 HDMI sound build
synthesize the same [eight voices](audio.md). FPGA status exposes the
latest event and an eight-bit event count. The audio variant also reports
a sample counter and a decay indicator for non-silent output.
The BDD7 build keeps video-only signalling. The Windows controller
can play the latest SFX event through a chosen PC audio endpoint over USB.

The 128-bit user scan returns a 0x4716 signature and seven little-endian
16-bit fields. A request selects the next coherent snapshot. The host
sends a following no-op scan to collect it. High command nibble 1 drives
keys, 2 controls execution, 3 writes a character, 4 reads a RAM word, and
5 selects register, video, RAM or port status. See [board.py](../tools/board.py)
and [top.v](../rtl/top.v). The CPU stops in phase 2 with its next instruction
ready. A frame step stops after a complete swap. The pixel clock continues
refreshing the current page while execution is frozen.

Command 5004 returns the character queue depth, INPUT, KEYS, rejected
count, accepted count, 4701 and 534C in low-to-high word order. The
16-bit counters wrap. Overflow counts as a dropped character even if
the report also supplied valid controls. Use `Board.inputs()` to decode it.

On D863, [flash boot](startup.md) and SRAM configuration both start in
mode 8E. ADxx selects the link mode on the next vertical blank. AD8E
selects the tested game audio, AD4E auditions the voices for 45 seconds
and AD00 restores video-only signalling. AE01 latches a digest of the last
frame's horizontal blanking symbols and selects the mode byte. AE02–AE05
read the digest low byte first through the sample counter field. AE06
and AE07 identify this peripheral with D6 and 29. AE00 restores the
rolling sample count. See the [link monitor](../tools/hdmi.py).

## Workshop

The BDD7 image supports cartridge replacement. Its extended 768-bit ER1
scan includes the original 128-bit response as
its low words. The extra 640 bits carry a 32-word sector, message ID,
rolling check, sector number, retirement count, status, ROM address width
and signature 4616. The top of an incoming scan contains the command,
response ID, check and sector. A short scan can still use all legacy
commands. The hard TAP requires padding at both ends of the serial path.

Only the guarded loader command 6E10 with ID 474E and check 1616 can put
the CPU into cartridge replacement. In this state a 7xxx command writes
32 words and returns their full synchronous readback. An 8xxx reads an
existing sector. 6E11 boots a normal cartridge. 6E12 boots with the
external word disk mapped to INPUT and OUT. Program memory is unwritable
by the G16 itself. Readback covers the complete 8,192 words including
the HALT padding.

In disk mode the processor stops at a retirement boundary for a cache
lookup after OUT(offset). There are 128 fully associative lines of 32 words,
with sequential tag search, FIFO replacement and dirty writeback. A clean
miss requests a sector. A dirty miss waits for acknowledgement of the
old line first. Command 9001 supplies a read and 9002 acknowledges a write.
Stale IDs are ignored and bad checks trigger a fresh request. HALT flushes
dirty sectors before the adapter reports completion. Sector checks are
16-bit transfer diagnostics. Generated ROMs are compared word for word.
See [workshop.v](../rtl/workshop.v) and [the protocol](forge.md).

## Gate simulation and rewind

The [CPU netlist](../genesis/nand.py) has 5,175 two-input NAND gates.
With the instruction engine the browser executes opcodes and samples
the circuit for inspection. With the NAND engine the settled outputs drive
each retirement, using packed latches. **Timed NAND** starts each
instruction from the preceding settled state. The event queue toggles
every changing wire at the same instant, then evaluates each affected
fan-out gate once for the next instant. Each NAND adds one ideal delay.
Short pulses survive on reconverging paths.

There are three input phases. First the register and external pins
settle, then the fetched instruction, then the RAM, program and two stack
responses selected by the settled address lines. Each written word starts
from its saved value and goes through cross-coupled NAND latches with
separate Load and Transfer phases. Inactive words are stored compactly.
The rest of the address space and the fixed ROMs use indexed lookups.
The delay model has no analogue effects, physical wire lengths or FPGA
clock calibration.

**Trace read bus** opens a separate diagnostic circuit over a snapshot of
the actual stored bits. It expands a single bit position for every word
in the selected memory. Two decoders split the address into low and high
halves. Their outputs meet at the word lines. Each selected cell drives
an active-low term into a balanced read tree. The panel simulates an
address change between two chosen rows with unit delays, including any
temporary pulses on the row drivers. The 4,096-word read column contains
20,993 NANDs, the 16,384-word program column 82,947, and a 32-slot stack
column 202. The ROM includes the HALT-filled region beyond the cartridge.
The inspector builds each circuit on first use. This keeps the ordinary
instruction fetch and operand lookups compact.

Both NAND engines use [Vesper's gate renderer](../web/raster.js) for the
screen. Each bit of a 32-bit variable represents a different pixel.
The beam circuit addresses the fixed sky and palette bands once. Object
gates compute coverage, clipping, pattern addresses, transparency and
pen numbers. The mixer selects RGB565 and expands the channels. The
renderer uses settled values. The inspector traces delay events for the
selected peripheral and sample, without simulating a serial cable or
every physical pixel clock in real time.

[History](../web/rewind.js) records frame boundaries, input values and
the instruction index of each RAM store. A seek restores a checkpoint
and silently re-executes the instruction engine up to the selected
instruction. Timed inspection uses the actual predecessor for that point.
The visible display list refers to the preceding frame's PUTs. Replaying
that frame and counting PUTs identifies each object word unambiguously.
The call view follows the return stack and subtracts one from each return
address to identify its CALL. Code that wraps the stack or modifies
control flow without CALL cannot be fully unwound this way.

## Board and reference material

The 27 MHz input is pin 4. The PLL multiplies by 55/4 to 371.25 MHz.
CLKDIV produces a 74.25 MHz pixel clock. OSER10 and differential output
buffers serialize one ten-bit symbol per lane per pixel, least significant
bit first. Timing is 1650 × 750 total with 1280 × 720 active, positive H sync
at 1390–1429 and V sync at 725–729. See the [constraints](../rtl/tang.cst)
and [clock and serializer wiring](../rtl/phy.v).

Board and protocol references used during bring-up include the
[Sipeed board description](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html),
[Sipeed HDMI pins](https://github.com/sipeed/TangNano-20K-example/blob/main/hdmi/src/hdmi.cst),
[Sipeed UART pins](https://github.com/sipeed/TangNano-20K-example/blob/main/uart/src/top.cst),
[FTDI MPSSE command reference](https://ftdichip.com/wp-content/uploads/2020/08/AN_108_Command_Processor_for_MPSSE_and_MCU_Host_Bus_Emulation_Modes.pdf)
and [Gowin programming sequence in openFPGALoader](https://github.com/trabucayre/openFPGALoader/blob/master/src/gowin.cpp).
The project uses [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
and [Apicula](https://github.com/YosysHQ/apicula) as development tools.
