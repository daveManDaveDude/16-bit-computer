# Genesis engineering journal

## 27 December 2026 · Bring-up

The checkout started empty. The supplied repository had no refs. The only preinstalled
hardware interface on this Windows host was a dual FTDI-compatible USB debugger. I
installed OSS CAD Suite locally under the ignored .tools directory and checked its
release digest. I chose open development tools so that the build can be repeated
without registering a proprietary tool licence.

* Default openFPGALoader detection failed even outside the sandbox (usb_open -4).
  Windows already has the working FTDI D2XX driver for both debugger channels. Keep
  the driver and use a small SRAM-only adapter for A. Reserve B for bidirectional
  keyboard and diagnostic traffic. Do not replace either USB driver.
* Start with colour bars, a moving locator, a one-pixel border and live serial
  telemetry. A successful JTAG transfer alone says nothing about the TV.
* Choose 1280 × 720 progressive at 60 Hz with a 320 × 180 logical raster. This
  gives square pixels with exact 4× enlargement and a standard TV signal. The 27 MHz
  crystal, ×55/4 PLL, 5:1 clock divider and DDR serializers give 742.5 Mb/s per
  data lane. Use video-only DVI signalling over the HDMI connector initially.

### First light

* ABC truncated the sandbox temporary directory at a hash character, preventing
  synthesis. Point TEMP, TMP and TMPDIR at the local build directory.
* JTAG returned 0000081b. Volatile configuration set DONE and the expected
  USERCODE. The owner confirmed the bars and moving marker on HDMI 2 and then
  reported slight flicker. Treat video stability separately from configuration.
* The debugger console worked at 115200 but neither D2XX nor the COM API received
  a reliable byte stream from the FPGA, even with a direct RX to TX loopback.
  Moving the UART to the crystal ruled out reliance on the pixel clock. The new
  internal probe proved that PC-to-FPGA serial bytes do arrive at pin 70.
* Expose a Gowin ER1 scan register for two-way control and inspection. Synthesis
  pruned an unused black box until marked keep. Sampling TCK with the 27 MHz
  system clock was unreliable. A shift register clocked directly from the TAP
  and one bit of padding at both ends gave zero echo errors over 3 × 1,000
  transfers. Respect hold checks on TCK as well as setup on the pixel clock.

### Machine and proof

* G16 uses an accumulator, an index register and independent 32-word operand and
  return stacks. A narrow branch saves a word in small loops. A second word
  escapes the 12-bit immediate limit. Fetch, operand selection and retirement
  are separate clocks so the FPGA can infer synchronous block memories.
* Three descriptions were written separately. The NAND circuit has 5,175
  two-input nodes before constant folding. The interpreter uses word arithmetic.
  The Verilog uses case dispatch and synchronous storage. Directed and random
  lockstep runs matched, including stalled page flips. Yosys SAT discharged the
  single-retirement miter for arbitrary register values, instruction and
  memory responses. That proof is scoped to the combinational state transition.
* The Windows Icarus compiler crashed on exit in a restricted shell that used
  a sandbox temporary path. The same binary ran normally in the user shell.
  Kept nonzero exits fatal even when a .vvp happened to exist.
* Glimmer is a direct compiler with a hand-written scanner, precedence parser
  and a call graph to save recursive frames. Recursive Fibonacci, edge cases
  and division tests passed. BITWISE and logical truth are distinct. A check
  for the X key initially ANDed 8 with 1, so it could never fire. Normalize
  the key mask before combining it with a Boolean.

### Sundiver first playable

* The 320 × 180 backdrop uses 4-bit pixels with 16 new pens per four rows.
  The quantized first scene has 370 distinct RGB565 colours. Transparent
  sprites, 8 × 8 glyphs and spans share a line compositor. It draws one line
  ahead, with up to 6,600 clocks for each 4× group. A toggle handshake swaps
  complete lists only in blanking. No external SDRAM is needed.
* Compared every visible HDMI pixel before encoding, all 921,600 per frame,
  against the Python renderer for the title and a flight/clipping stress scene.
  Both passed. Enlarging JTAG to 128 bits exposed four hold violations. Moving
  the shift data across opposite clock edges cleared hold checks.
* First combined route (seed 2) used 2,740 LUT4, 1,445 FF and 39/46 block RAMs.
  The pixel clock passed at 104.11 MHz versus 74.25 required. SRAM USERCODE
  5eb4 ran the compiled 5,131-word cartridge. The first five stepped frames
  matched the emulator on every recorded instruction count, display-list
  checksum and pixel checksum. The first took 16,285 instructions and emitted
  129 objects. The first 720p frame checksum was 48118 (decimal).

### Board acceptance and a recorded flight

* The owner saw a stable game picture on HDMI 2 and confirmed both buttons.
  The slight flicker reported for the earlier bars was absent in the game.
  Leave flash untouched. Keep the game in SRAM and supply a reload command.
* I wrote an input-only autopilot that reads the same Glimmer variables as the
  debugger. It cleared two normal waves and the first carrier, reaching wave
  four with 4,350 points, eight Novas and a best chain of five. Worst observed
  frame was 29,647 instructions against a 150,000 instruction budget.
* Sent those same inputs to the physical board over ER1, one swap at a time.
  The hardware latches controls at SHOW so the host has to send the following
  frame's keys. All 3,180 CPU snapshots and command hashes agreed, covering
  61,368,629 retired instructions in 53.1 seconds. Also checked 203 RAM reads
  and 3,180 rolling scan hashes. These 16-bit checksums can collide, so I kept
  independent exact pixel comparisons in simulation.
* An independent link decoder initially demanded the smallest possible total
  absolute running disparity. A counterexample gave 4 versus 2. TMDS actually
  balances the payload against prior disparity, with a special rule for a
  neutral payload or history. Fixed the test. All 65,536 ordered byte pairs
  and the four blank codes passed, as did UART loopback and invalid framing.

### Workbench and gate expansion

* A single offline HTML file embeds the compiled ROM, textures, netlists,
  original source, symbols and source map. Confirmed launch, movement, shots,
  pause, source, RAM, single-instruction and NAND frame steps in the browser.
  Fixed a breakpoint blind spot at the first instruction after SHOW.
* Model storage with two non-overlapping cross-coupled NAND latches. Python
  evaluates all rows of a memory plane as bits of one wide integer. Rendering
  uses a similar trick with one lane per logical sample. Netlists for sprite
  addressing, alpha, raster and palette now agree with the reference renderer
  and RTL, including offscreen wrap, flips, doubling and the two sky controls.
* A pixel picker follows a visible texel through its palette and TMDS encoding.
  Looking up the previous byte alone was insufficient to reproduce the encoder.
  Replaying from the start of the active line gives the correct disparity.
  Each RAM word remembers its previous contents for latch replay. The event
  timeline has a unit transport delay per NAND, without analogue timing claims.

### Beacon, BASIC and first portable build

* The keyboard could select a desktop item, but the two physical buttons
  initially only moved the cursor. Accumulate both edges until release.
  The resulting gesture works with staggered thumbs. A hold through the game
  menu is ignored until both switches are up. Added a six-digit score with
  explicit decimal carry and a cap, and stopped a final collision from being
  overwritten by a same-frame victory.
* Wrote Orbit BASIC in Glimmer. INPUT carries printable ASCII with a toggling
  bit, allowing repeated letters. The G16 reads and interprets lines held
  in work RAM. Added a foreground-only PC keyboard window and verified
  overlapping bindings. A stale pending bit on a second binding used to hold
  a released direction. The regression now covers this case.
* Four densely populated editor lines and a full prompt overflowed the
  255-object hardware list. Reducing the line count was insufficient. Trading
  the panel drop shadow for a solid fill and a top rule kept the source readable.
  The desktop recording peaks at 250 objects including the launcher. The editor
  now displays the executing line instead of the unoccupied number after it.
* The packaged 6,850-word build uses 3,333 work words, 2,741 LUT4, 1,445 FF
  and 39 block RAMs. The routed pixel path passed at 101.34 MHz. Two different
  initial program images reported the same 0x1616 USERCODE. Added checks of
  complete bitstream and synthesis input digests at packaging and kept the
  physical replays as an independent end-to-end test.
* Reloaded the packaged SRAM bytes and compared 1,000 individual steps plus
  135 writes. The 617-frame desktop/BASIC run matched over 12,310,204
  instructions. The 3,180-frame game run matched over 62,068,418 instructions.
  These are sampled comparisons at frame boundaries in addition to the first
  1,000 single steps. The game reached wave four with 4,350 points. The
  owner-confirmed HDMI and physical button check was on the earlier playable
  build. All later board checks here used the internal probe.

### Bootstrapping Glimmer

* I kept the Python parser and assembler as the seed and wrote a second
  compiler in Glimmer. Its only host I/O is a word disk on INPUT/OUT. A
  source tree, token stream and output image do not fit together in 4,096
  work words. Moving the streams to disk leaves 1,552 static RAM words in use.
  Explicit expression arrays keep the compiler's own recursion shallow.
* Cross-checks exposed differences in optional LET statements, constant
  declaration order, empty ELSE blocks and one-byte strings. Added negative
  tests with filenames and line numbers, cyclic includes, mutual recursion
  and seeded arithmetic expressions. The unchanged game ROM is still 6,850
  words. Debug locations at generated control flow need not be identical.
* The Studio editor runs the compiler on a second simulated G16. Checked a
  deliberately unknown variable on line 2, corrected it, stepped through the
  source mapping and rebuilt Beacon and Sundiver. Orbit accepted RUN and
  animated the example ship. On a narrow display the editor retains a
  scrollable workspace with the project controls below it.
* Independently booted the compiler in Icarus with the source text as a
  read-only disk. The compiler generated itself in 11,269,426 instructions,
  twice. All 5,517 words matched. Its unpadded little-endian SHA-256 was
  `092183b5dd3fd02594ee79de47c3aaf37145f8a579230f9ba9bcd64c1b4cc689`.
  The second generation built Beacon and Sundiver in 10,720,349 instructions,
  matching the Python seed output byte for byte. The Python G16 independently
  agreed on the retirement counts and disk results.
* The browser NAND engine used to allocate an array of over 5,000 wires at
  every instruction. Rotating two buffers and copying only the trace being
  inspected took a local Node run from about 109,000 to 135,000 instructions
  per second. Full speed gameplay uses the instruction engine.

### The board compiles its own compiler

* Running the compiler on hardware required somewhere to put its disk.
  The RAM budget had seven free blocks and the compiler made 254,331
  disk accesses per self-build. An instrumented run compared cache sizes,
  sector sizes and replacement policies. A four-block cache with 128 lines
  of 32 words, sequential lookup and FIFO replacement reduced that to
  9,271 reads and 2,800 writes on the wire. No SDRAM or driver changes.
* The first wider probe passed simulation and timing, but the physical
  board returned processor state for every view. An overshift test sent
  0xAA patterns through the full scan chain. Each isolated high bit was
  spreading into an adjacent bit, even at 250 kHz. Sampling the hard
  TAP's data on the opposite edge fixed the problem. Added an echo test
  before allowing an upload. Boot holds the CPU in reset during replacement
  and every one of the 8,192 words gets an independent readback.
* The integrated bench deliberately sends a stale reply, a bad sector check
  and a bad write acknowledgement. The tiny sprite build takes 107,776
  instructions. Both Icarus and the board issued 96 reads and 80 writes.
  Full integrated Icarus runs reproduced all three ROM images and both
  hardware transfer counts, including the game build's 8,925 reads and
  2,779 writes.
* Physical SRAM image 0D5F, route seed 2, uses 5,767 LUT4, 4,430 DFF and
  43 of 46 BSRAM blocks. The pixel path passed at 107.24 MHz. Two complete
  hardware self-builds took 13.7 and 13.6 seconds in the compiler, each
  producing an identical 5,517 words after 11,269,426 retirements. Generation
  two built the 6,850-word game and OS on the FPGA in 13.2 seconds. The
  PC served the disk, checked the results and loaded them back onto G16.
* Ran the physical tests without replacing that board-built cartridge.
  All 1,000 single steps and 135 stores matched. Both the 617-frame desktop
  recording and 3,180-frame game recording passed, including every expected
  scan hash and 259 sampled RAM reads. The two recordings cover 74,378,622
  instructions at frame boundaries. The physical cartridge was left at
  the title. Studio ROMs and Glimmer sources can now be loaded from the
  extracted package using Load Cartridge.cmd.

* The first repeat from an extracted ZIP reported a fault after 8,538,339
  instructions in generation two. The game restored itself. At that count
  the reference is between OUT(offset) and INPUT, an active cache lookup.
  An asynchronous status scan can catch an intermediate combination of
  bits. Require two identical complete mailbox readings and the expected
  next message ID before processing a request. A persistent fault remains
  fatal. Added tests for a transient fault, a changing address, a stale ID
  and wraparound. A fresh extraction self-compiled twice in 19.1 seconds
  each, then built the game in 18.5 seconds with identical words. The
  extracted folder contains no implementation of the host compiler.
* Tested foreground keyboard control on the real board, including Esc to
  Beacon, freeze and instruction stepping. Frame step changed the counter
  from 4,279 to 4,280. F10 interacts with the Windows menu key. Added F7
  and clickable debugger controls as well as a readout of the instruction.

### Checking every frame and following a short pulse

* The USB replay compares compact display hashes and sampled data. That is
  useful at video rate, but a bad word outside the sampled addresses could
  go unnoticed. Added a separate replay against full Python state, one
  frame per record. Icarus and the Node pair read the vectors independently.
  The 617-frame desktop run took 95.0 seconds. The 3,180-frame flight took
  479.2 seconds. Both passed. That covers 74,378,622 instructions checked
  between the two browser engines and 15,552,512 RAM words and 243,008
  stack slots checked per implementation at frame boundaries.
* Driving every changed input at once let an operand arrive before its
  address. The timing inspector now settles registers, fetch and operands
  separately. Feedback storage has five intervals with non-overlapping
  enables. A two-gate test catches a one-delay pulse whose end value is
  unchanged. The search ignores edges in separate phases.
* Scrubbing used to replace the live sample with the instruction at the
  end of the frame. Pin the original trace for replay. Regular debugger
  pauses preserve the real predecessor as well. The first version of the
  extra buffer left wire 1 low. Replaying its events exposed the missing
  VCC constant. A regression checks all wires against the settled sample.
* The first timing panel squeezed gate labels down to six pixels at 720p.
  Allocate rows per actual leaf and move labels to the side on short
  screens. A first-open check caught the canvas drawing before its first
  layout. Fixed the initialization order and retested at 1280 and 375 CSS
  pixels wide, including pulse search, stack writes and pixel lookup.

### Eight voices and an HDMI receiver

* The first game image used DVI signalling. Its SFX writes reached a
  counter on the FPGA but only the simulator made sound. Kept the tested
  image from 0462b4b locally and built a second transmitter. The two
  configurations share the same cartridge, display, clocks and serializers.
* Eight voices share a signed multiplier. A time slot needs only 89 clocks.
  This left all three free block memories available. Sending a sample on
  every line would give 45 kHz. Sending one extra on every fifteenth line
  produces 48 kHz. The audio clock reference repeats every 45 lines, so
  the schedule repeats after three video frames. The counter must continue
  across a frame boundary.
* Replaced the browser's random noise and oscillator ramps with an integer
  renderer. Exact agreement on 35,000 stereo samples including retriggers.
  A receiver checked 2,764,800 RGB pixels, control periods, 4,500 recovered
  packets and 2,400 stereo samples. A deliberate change to a valid TERC4
  symbol was rejected by the BCH check.
* Routing with seed 2 passed at 110.01 MHz for HDMI sound, USERCODE 9C7E,
  with 7,106 LUT4, 5,413 DFF and 43 BSRAM. Moving the video instantiation
  also changed the video-only route to A2E9, 112.36 MHz. Loaded both into
  volatile SRAM in turn. Each passed 1,000 steps, 135 stores and the full
  3,797-frame physical replay. The audio variant reported an active mixer
  and 23 distinct sample counter readings across 24 launch frames.
  These digital checks stop before the speakers.

### The TV caught a gap in the receiver

* The owner saw the 9C7E picture go black and recover repeatedly. No
  effects reached the TV speakers. Restored A2E9 immediately in SRAM.
  A good mixer probe and a zero BCH syndrome had been insufficient.
* Rechecked the data island against HDMI figure 5-3 and the preamble
  compliance checks linked from [Sound](audio.md). Channel 0 D3 was
  stuck high. The first character after the leading guard must clear it.
  A new receiver assertion failed on the old capture at character zero
  of the very first line. Fixed the transmitter at pixel 1440. Deliberately
  damaged characters 0, 1 and 32 to check both sides of the boundary.
* Replaced the test pattern and assumed four-stage delay in the link
  bench with Vesper, two game display lists, and page flips. Decoded all
  2,764,800 RGB pixels and 2,400 sample pairs from the new transmission.
  Route 0D2E uses 7,059 LUT4, 5,413 DFF and 43 BSRAM. Pixel clock maximum
  was 108.74 MHz against 74.25 MHz required.
* Added two parts to the inspector. A 3,068-NAND voice circuit unrolls
  the signed shift-and-add operations and a 2,675-NAND circuit produces
  the sample packet characters. Verified all 106,496 updates from the
  eight effects against the browser renderer and 72,000 three-lane
  characters against the RTL output.
  The waveform picker can isolate Nova at sample 8,145, trace the packet,
  then follow the last sound triggered in the game.
* Loaded 0D2E into SRAM. The physical board again matched 1,000 steps,
  135 writes and all 3,797 frame snapshots, with 23 different sample
  counter readings across the 24-frame audio check. The mixer hit 7/7.
  The TV showed a continuous black picture. Fixing D3 was necessary for
  the protocol but failed to restore the link. The end-to-end cause
  remains unresolved. Restored the video-only A2E9 and the owner confirmed
  a stable picture again on HDMI 2. Withdrew the audio configuration from
  the portable ZIP. Keep the experimental sources and tests for diagnosis.

### PC audio without changing the stable board

* Measured 400 USB port reads on A2E9 while leaving the game running.
  Median 0.268 ms, 99th percentile 0.375 ms, no status errors. The port
  reports one SFX code and an eight-bit sequence counter. In the recorded
  flight 438 writes occurred in 413 separate game frames. A polling host
  can miss earlier effects in a burst. It never needs to stop the CPU.
* Added a controller output selector and eight WinMM voices. All 106,496
  stereo pairs matched the browser. A silent retrigger test initially
  returned error 33. The flag for a queued wave header is 0x10. Corrected
  the flag and retested eight buffers at once, including reuse of a playing
  buffer and closure while active. Verified the actual hidden controller
  window with a simulated port crossing from 255 to 0. No audio was sent
  to the TV and no system sound setting changed.

### Following a pixel back to its source

* The workbench originally drew a frame using the fast reference renderer
  even when the CPU ran through NANDs. Evaluating every gate separately
  for every texel made interactive use impractical. Packed 32 independent
  columns into each JavaScript word and cached the immutable background
  addresses. The beam, object and mixer circuits now draw both gate modes.
  Checked all four background modes, edge wrapping, zero ink and randomly
  populated 255-object pages. The command line can also render with NANDs.
* A trace constructed from two settled samples showed delays but could
  hide a dependency on the answer. Added a mode where the actual event
  queue drives retirement. It settles addresses before applying memory
  responses and clocks written words through cross-coupled NANDs. Disabled
  the ordinary CPU evaluator as a test. The first 16,287 instructions to
  the title produced 12,703,050 CPU pin and gate changes over 975,974
  settling units. The gate and instruction PNGs matched byte for byte.
* Short button taps could disappear while waiting for a slow frame.
  Remember new presses until the next input latch. Split F8 into short
  batches and allow Pause to interrupt. An OUT followed by HALT after
  the last SHOW also changed a CLI capture prematurely. Latch the style
  with SHOW in both Python machines, as Vesper does. Added a regression
  for this case and a guard against overwriting the input with its PNG.
* A full trace of every gate was unnecessary for reverse stepping.
  Keep the last 600 frame intervals and replay from the selected
  checkpoint. Track store positions including repeated values. Tested
  all 188 PUTs of one flight frame, 100 RAM writers, ring wrap, HALT
  and branching in the middle of an unfinished page.
* In the offline browser a click at (159,156) on the player ship led to
  object 56, then PUT at $008D in bios.gl. The age variable led to a
  store at $088A in flight.gl. In a separate capture the call stack
  traced a status bar back to sundiver.gl line 57. Setting a breakpoint
  there stopped execution at $0B69. Drawing thousands of disassembly rows
  made scrolling slow, so the listing now keeps just the visible rows
  and a margin. Checked the rewind controls at 375 CSS pixels as well.

### Replay through the whole CPU

* Ran `python -m tools.verify --endurance --full --timed 4`. Both
  recordings passed all 74,378,622 instruction checks. The four timed
  workers per recording observed 59,322,791,525 CPU pin and gate changes
  across 4,437,597,972 settling units. Every settled wire matched. The
  NAND and instruction renderers agreed on all 218,707,200 logical
  pixels, including pen and winning object.
* The original SAT comparison started at an accepted retirement. Added
  a second check on an arbitrary clock edge. It covers phase changes,
  address selection, sampled instruction and operands, reset, halt,
  stalls, both stacks and all visible retirement effects. The zeroed
  stack initializers could hide an incorrect read on the first edge.
  Removed the initialization assumptions in this proof and observed a
  symbolic stack slot. Verified that the solver finds a counterexample
  for an always-zero read, a wrong CALL return address and an early SHOW.
* The integrated Verilog Workshop, including cache evictions, completed
  both generations in 11,269,426 instructions each, then built the game
  and OS in 10,720,349. All 5,517 compiler and 6,850 game words matched.
* Packed the physical test's 3,180 input masks in the offline workbench,
  bound to the game ROM digest. A fresh title offers Watch flight. The
  browser stopped at frame 3,180 with 4,350 points and two lives.
  Rewound into the carrier fight at frame 2,760 and took control with
  one arrow key. Tested the same action with touch controls at 375
  pixels wide. A custom Drift cartridge had no demo controls.

### Following every pixel to the serializer

* The Icarus endurance bench accepts display requests early to avoid
  simulating blank lines. The physical JTAG scan hashes can collide.
  To check the entire path without either shortcut I added a separate
  Verilator bench using the production processor, synchronous memories,
  mailbox, raster, Vesper and video-only TMDS link. A Node process
  streams raw architectural state and NAND pixels to a C++ decoder.
* GNU make in WSL interpreted the Windows drive letter in Verilator's
  generated dependencies as a target pattern. Passed the Linux tool
  path and rebuilt all objects for that configuration. No additional
  package or driver was installed. Checked the clock alignment over
  three frames, then flipped a bit in A and the last logical pixel in
  separate reference streams. The receiver rejected both faults.
* The full dual-clock run passed all 3,797 frames. It compared every
  retirement, 7,860,346 RAM stores, 3,499,315,200 visible physical
  pixels and 1,199,472,300 blanking clocks. All 14,096,362,500 TMDS
  symbols decoded correctly. The 617 desktop frames took 90.7 seconds
  and the 3,180 game frames took 464.3 seconds. This establishes what
  reached the serializer inputs in simulation. The real TV check remains
  the separate evidence for a stable picture.

### Memory columns and portable builds

* The latch view showed a write, but an indexed read skipped the address
  decoder entirely in the browser. Added a diagnostic bus that drives two
  addresses into the same snapshot. It builds a full column on demand.
  ROM alone uses 99,347 wires, so the old 16-bit wire numbers were too
  small. Pick the array width by circuit size. Compared each previously
  used circuit's full input list with the original wiring.
* Swept all 20,544 addresses of program memory, work RAM and the two
  stacks, then each bit position. In the browser the pilot variable led
  from row 20 to its last write. Reading ROM from $3FFE to $0000 showed
  418 transitions and a pulse on wire 99342 even though the selected
  data bit started and ended high.
* Extracted a fresh source archive at fb680d7 with no generated files.
  Built both routes with seed 2. All 33 Python tests, the Node tests,
  quick timed replay, formal targets and both routes passed. The stable
  A2E9 file had SHA-256
  `da51816ce7b449a262ca17c0a66be7901028a92121fbe5495a143969b066e53e`.
  Both that image and the portable ZIP matched the originals byte for byte.
* Expanded the portable ZIP to include the full source and illustrations,
  keeping only the stable configuration. Check relative documentation
  links inside the archive and include only reviewed source paths. Compare
  the current source, artwork, program words and demonstration before
  producing a release so stale files in build cannot silently change it.

### Separating the HDMI protocol from the physical output

* Added a live link switch. It starts with video only and samples a held
  request at the next vertical blank. Test requests last 2,700 refreshes.
  A dedicated test plays the ordinary launch and blaster effects on a
  repeating schedule without modifying the game. A regression test walks
  all 2,700 countdown ticks, the held mode and a manual return.
* Tried a shorter data island before HSYNC. Use an extra packet only when
  carrying a clock or InfoFrame. Align VSYNC changes to the leading edge
  of horizontal sync. Keep both choices selectable so that we can compare
  them on a single route. The three-frame receiver recovered all 2,400
  samples and every pixel. Also compared 118,400 groups of three encoded
  symbols across ten configurations with an independent Python source.
* Added a 32-bit signature of all three ten-bit words during the 370 clocks
  of horizontal blank on each of the 750 lines. A scan command latches
  the latest completed value for reading over USB. Aim to separate a
  transmitter error from loss of lock after serialization. An exact
  comparison of the individual symbols is still a simulation test.
* The first route missed our conservative 74.25 MHz target on the 27 MHz
  oscillator path. Seed 3 passed. Loaded C99C with no preambles or data
  islands enabled. The physical signature was d0df4de2, as predicted,
  but the owner saw a black screen. C99C used a clock divider on the
  left edge. The working A2E9 divider was at X28Y54/CLKDIV_HCLK1_SECT0.
* Constrained that divider and rerouted with seed 4. BBCB had the exact
  same fast clock path as A2E9 and the same d0df4de2 signature. Still
  black on HDMI 2, before enabling any sound. This disproves the idea
  that bad HDMI packets alone account for the failures. Restored A2E9,
  confirmed stable again. Its rebuilt bitstream matched the backup.
* Isolated the serializer reset with a dedicated shift register and
  temporarily removed the wide cartridge interface, retaining the
  ordinary JTAG debugger and the same ROM. This reduced the design from
  5,672 to 2,692 registers. The 19F8 route passed at 103.76 MHz on the
  pixel path. The board reported d0df4de2 in video-only mode.
* On 19F8 the owner saw a stable game with slight whole-picture movement
  in video-only mode. AD4E sent live HDMI sound in short islands, aligned
  the sync edges and played launch and blaster effects every 2.5 seconds.
  The owner heard the sounds and kept the picture. The hardware returned
  to mode 00 after 45 seconds, with signature d0df4de2 again.
* Sent AD8E on that same route to enable normal game effects indefinitely
  while powered. At the quiet title the board produced exactly the six
  predicted blanking signatures, 1620fac6, 3a2a9d34, 4bddc8bd, 657dd628,
  b1ffa40d and e95266e8. No errors or loss of PLL lock were reported.
  The owner launched using the board buttons, heard the game and confirmed
  the picture stayed on and the whole-picture movement had disappeared.
  Left 19F8 in mode 8E on the board.
* The gain from each individual change remains uncertain. The smaller
  netlist and dedicated serializer reset changed together. In mode 8E
  both the sync phase and HDMI signalling differ from DVI. Do not claim
  that a single clock path, reset edge or packet change explains all
  previous black screens. Keep A2E9 available for cartridge development.
* Added a Verilator receiver that reconstructs packets and checks every
  sample against the game's SFX retirements and the web renderer's voice
  tables. The combined desktop and flight replay passed at 3,797 frames,
  74,378,622 instructions, 3,499,315,200 visible pixels, 2,918,627 packets
  and 3,037,600 stereo samples. It rejected deliberate errors in the CPU
  state, final pixel, packet data and expected PCM.
* Built both configurations again from one conditional source tree with
  seed 2. The two files matched the hardware-tested copies exactly.
  The SHA-256 of 19F8 is
  `5ba62de141f95bdd8ed4db9661092a7c274391a3b15e260d7e1cd2443c32c84a`.
  The HDMI launcher selects 8E and checks it after loading. A bare 19F8
  starts in mode 00. Added tests for failed selection and recovery.

### 27 December 2026 · Autonomous TV startup

* The previous game needed AD8E from a PC after loading. Made 8E the
  default of the TV transmitter and kept the diagnostic switch. Changed
  the normal scanout test to withhold the mode request. The simulator
  now fails if the new image depends on its loader to start audio.
* Routed both images with seed 2. The TV build D863 uses 4,792 LUT4s,
  2,884 registers and 39 of 46 block RAMs. Its pixel path reported
  105.61 MHz against the 74.25 MHz target. BDD7, the video-only Workshop
  build, reported 96.79 MHz. Only D863 was put on the TV in this round.
  Its .fs SHA-256 is
  `2a97ededaec7d5b55cc756a137f8dea57d42c267a7acef94fed3d343415d683e`.
* First tried the TV image in temporary SRAM. The physical mode was 8E
  without an enable command. All six quiet signatures matched. The owner
  confirmed a steady picture and game effects through the TV.
* Tested reads separately before enabling any flash operation. The
  existing D2XX transport can reach the external SPI chip using Gowin's
  MSPI instruction. The data comes back a bit late. A one-bit correction
  and per-byte reversal produced the expected JEDEC ID, SFDP geometry
  and bitstream header. The flash holds the bytes in file bit order.
  The reversed SRAM transport buffer would be wrong here.
* Two complete 8 MiB reads, at 2,048 and 2,032 bytes per transfer,
  produced an identical local backup. Rehearsed the install and restore
  on a simulated SPI NOR using the actual FTDI byte stream. The whole
  chip matched the backup after 3,767 erase or page commands each way.
  A separate test protects newer data beyond the 907,418-byte stream,
  including the last 1,894 bytes sharing its final erase sector.
* With approval, backed up the original image again and programmed all
  222 changed sectors. The two saved images matched. Verified each sector
  and all 8 MiB including the region outside the update. The first RELOAD
  check timed out at status 4460. A fresh probe read 6020, DONE and D863.
  The CPU was advancing, the PLL was locked and HDMI was already in 8E.
  The silent link matched all six signatures over 100 different sample
  counter readings. No additional flash write or SRAM upload was needed.
* A cold start with USB power removed and reconnected produced a steady
  picture and game sounds on HDMI 2, confirmed by the owner. Separated
  the startup timeout from write verification. Allow two quiet seconds
  and poll every 100 ms for up to ten more. Added simulations for slow
  startup, a stuck board and a wrong USERCODE. Kept the backups private.
  Restoring the previous image remains an offline test.

### 27 December 2026 · A pointer for Beacon

* Used the onboard UART for input and JTAG for initial identification.
  No driver changes or USB host logic on the G16. A SLIP envelope carries
  two control masks, one text event, a one-based 320 × 180 pixel position
  and a CRC. Split the coordinate across the upper bytes of KEYS and INPUT
  on the same SHOW. Keeping the original low bytes preserves old controls.
  Orbit must mask INPUT before comparing the strobe or motion types text.
* The first UART test checked combinational output in the same simulation
  instant as changing typing mode. Sampling after it settled fixed the
  test. Added checks for invalid escapes, CRC failures, queue overflow,
  timeout and resynchronisation. A second bench sends 53 serial reports
  to the real top module and compares every drawing object, frame cost,
  control word and BASIC result with the Python CPU.
* On D863, opened Beacon, paged the RAM monitor forward and back, selected
  Orbit BASIC, typed a short program and clicked Run. The real processor
  returned 2026 with no interpreter fault. The serial counters recorded
  257 accepted reports and zero rejects. This used scripted input through
  UART B. The displayed pointer and interpretation of each click run
  in Glimmer on the FPGA.
* The hidden Tk test exercises focus loss, a pending key and a return
  to neutral. Windows Tk maps Num Lock to Mod1. The first shortcut filter
  could block ordinary keys with Num Lock on. Corrected the mask and
  added a regression. The browser development server also missed the
  new pointer script. Shared its resource list with the offline builder.
  Tested clicking and typing in a browser, including 02026 on screen,
  mouse flight and returning to a suspended session.
* Checked all 57,600 coordinates and 633 frames of pointer interaction.
  The peak was 254 objects and 33,540 instructions in the test. The new
  ROM is 7,326 words with 3,338 static work words. Forge rebuilt itself
  twice on the Verilog CPU, with and without the Workshop cache. Both
  5,517-word stages were identical. Compiling the new OS and game took
  11,352,942 retirements and produced the same words as the seed.
* The recorded flight kept all 3,180 input masks and its 4,350-point
  finish on wave four. The new desktop and flight passed the continuous
  NAND, ISA and RTL replay for 74,550,204 instructions over 3,797 frames.
  The independent HDMI receiver checked 3,499,315,200 active pixels,
  2,918,627 packets and 3,037,600 stereo samples without a mode command.
* Replayed the 53 serial frames separately through both NAND modes,
  the instruction engines and the Verilog memory system. All 1,183,774
  retirements and 3,052,800 logical pixels matched. The delayed run
  observed 991,744,321 CPU pin and gate changes. Also simulated recovery
  with a missing first page, an interrupted middle erase and a blank
  startup region. Each restored the original stream while preserving
  markers in the partial sector and at the end of the chip.

### 27 December 2026 · An 8 MiB desktop

* The cartridge had 8 KiB of work RAM. Reserving that for files,
  compilation and a 720p screen would leave little room for programs.
  Wrote a controller for the GW2AR's four-bank, 32-bit SDRAM. The
  board now writes, checks and clears all 2,097,152 words before accepting
  a mounted desktop. The boot flash and working SDRAM are separate
  64-Mbit parts. [Sipeed specifications](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html)
  and the [Gowin organisation table](https://cdn.gowinsemi.com.cn/DS226E.pdf#page=15)
  give the capacities.
* A 16-bit direct framebuffer would need more bandwidth for active
  scanout alone than the entire peak memory bus at 27 MHz. Used two
  128 × 40 pages of descriptors, native 10 × 18 text, an icon ROM,
  hardware pointer and two alternating background scanlines. A
  rectangle fill runs while G16 waits. F2 reuses the font at double
  size by selecting its four quadrants.
* Wrote the window manager, project disc, editor, build controls and
  accessories in Glimmer. A gap buffer and a 513-entry line table keep
  normal edits local. Early undo handling needed a separate record of
  both sides of a replacement so a large paste could be undone in one
  operation. Tested 1,250 mixed edits against ordinary strings, including
  history branches. Added searches with a prefix table so a long string
  of repeated characters takes a single pass.
* The desktop, Forge, applications and cartridge take turns on the
  same G16. A switch saves the 4,096 local words and reloads the code
  store. An application gets 16 private SDRAM banks. A first version
  of the browser model allowed a heap read to leak into the next
  ordinary INPUT. Reading the highest address followed by INPUT again
  now gives 4321 plus zero on the FPGA, in RTL and in the simulator.
* Building Memory exposed a seed compiler inconsistency. It accepted
  `step` as a parameter whereas Forge recognised a reserved word.
  Renamed that parameter and made the seed reject the same keywords.
  Forge compiled the eight desktop sources on the attached Tang.
  All 13,297 output words matched, from 14,811 tokens. The supervisor
  uses 1,394 local words. The two-pass bootstrap produced identical
  5,517-word compilers and the same 467-word loader and desktop binaries.

### 27 December 2026 · Tracking down a blank television

* Image 3855 produced the expected internal desktop picture but HDMI 2
  remained black, including in video-only mode. Returning to the original
  D863 cartridge restored the game. The failing layout used BUFG1 and
  a different divider spine. Compared the routed nets with D863, pinned
  BUFG0 and the divider site, then checked all four clock branches after
  routing. B550 showed a steady lighthouse on the TV with audio enabled.
  The test identifies a working routing arrangement. It cannot isolate
  the electrical cause of the failed layout.
* A rotate-and-XOR picture signature cancelled groups of repeated game
  scanlines. Replaced it with a 32-bit feedback shift over the final RGB
  values. An intermittent USB read of an old local word was a separate
  problem. CPU stalls can hold phase two for many cycles. Holding the
  operand once lets the synchronous RAM port serve the inspector during
  that wait. Delayed the snapshot until the read could complete.
* Routed A8A6 at 8,199 LUT4s, 6,180 flip-flops and 45 of 46 block RAMs.
  The final estimates were 103.52 MHz for the 74.25 MHz video clock
  and 88.69 MHz for the 27 MHz system domain. The original D863 and
  BDD7 images rebuilt byte for byte. A8A6 was loaded into temporary
  SRAM only. The installed D863 startup flash stayed in place.
* On the physical board the fixed-clock desktop signature was `1667cd35`,
  then `f0ed3d04` with F2 and `4243ec7e` with the large editor maximised.
  All three matched the simulator. The physical integration run sent
  278 UART reports with no rejects. Find, line navigation, a save and
  reopen, reconnect, compiler diagnostics, address `3FFFFF`, cancellation
  of a loop without SHOW, an animated sprite, preferences and a round
  trip through Sundiver passed. The event register saw the test chime
  and the launch effect. Audible sound at a TV remains a separate check.
* Added an independent receiver around the board top. Its first USB
  read took the low 640 bits of a 768-bit scan, including the legacy
  probe. Corrected the offset. Its first 42-field build timeout also
  expired during a legitimate task switch. The Sum result appeared
  45 fields after its source at 60 Hz, including the 6 MiB compiler and
  2 MiB application clears. The test now allows 80 fields, then requires
  the exact expected pixels.
* The receiver completed a cold memory sweep, 1,963 verified mount
  sectors and 232 scans. It decoded 213,811,200 active pixels, 178,331
  HDMI packets and 185,600 stereo samples. Thirteen complete reference
  pictures matched, including consecutive Flight frames, Sundiver and
  both returns. Separate tests compared 393,345 retirements, eight
  local and display memory snapshots and all of SDRAM, plus 228,356
  instructions through the NAND and delayed NAND models.
* A stale or changed PC folder can block reconnecting. Added a
  read-only rescue path that validates the running supervisor and
  reads both halves of the editor gap twice. Tested the live reader
  against Flight and tested suspended copies and filename collisions
  with isolated fixtures.
* The first Flight example could leave the visible screen if an arrow
  stayed down. Held each direction for 180 frames in the simulator and
  checked both limits. Used Go to Line and Save on the attached Tang to
  install those two changes in the untouched sample. The four mounted
  examples, four PC files and release copies agreed on readback. After
  the temporary save message cleared the online picture again matched
  `1667cd35`.
* A missing development tool could enter the hardware test's cleanup
  path before its first upload. Moved checks of the tools and disc ahead
  of the upload. A failed USB connection now leaves the session alone.
  A UART failure after loading still restores the desktop. Added tests
  for both cases and for conflicting status and load flags.
* Rebuilt all three FPGA images from the same inputs. All three hashes
  matched the tested binaries. Extracted the portable archive into a
  path with spaces, supplied the external CAD tool location, verified
  the 247 checksums and reproduced the ZIP byte for byte.

### 28 December 2026 · Separating USB detection from HDMI reception

* The launcher reported zero debuggers after a power cycle. Windows
  showed Code 43 and a failed device descriptor request on the same
  physical port as the previously working Tang. Moving to a different
  port restored both D2XX interfaces and the D863 image answered over
  JTAG. No driver replacement or flash operation was needed.
* With the input window running, D2XX instead returned two entries with
  their open flags set and their names blank. Added a read-only USB check,
  distinct messages for these cases, and a bounded wait for A and B
  on the same debugger before an interactive load. The Windows device
  list retained both the old debugger port and the failed descriptor
  after reconnection. Filtering for present errors avoided a false
  Code 43 warning on the working setup. Checked the failure branch with
  simulated port records and the reconnect case on the real machine.
* The reconnected Tang ran A8A6 with a matching image digest and no reported
  faults. HDMI 2 was black. Restoring B550 produced a picture. A longer
  test with the input pad showed occasional whole-screen dropouts even
  on B550. Its clock and serializer routing provided a useful reference,
  but the available digital probes cannot observe the TV receiver.
* An ordinary PLL location attribute left the PLL on the left in 8ACA.
  Explicit binding put it on the right. The 5398 image matched B550's
  fast clock routing and reset source placement. The TV still cut out.
  Binding all 21 reset connections in 2D1A also fell short. Constraining
  the data registers alone allowed the placer to move them. Constraining
  their lookup tables alone left 30 unbound registers.
* Placed both halves of each pair and reserved the 212 data connections
  to the three output lanes. AA18 matched the reference output routes
  and rebuilt byte for byte. The final pixel and system estimates were
  100.29 and 84.42 MHz. Reduced idle ER1 traffic separately, retaining
  full UART input and the two-read check before acknowledging a save.
  On the Tang, the three picture digests, saved file, compiler, memory,
  game and sound-event checks passed with 278 accepted UART reports
  and no rejects. HDMI 2 was worse. The transmitter reported lock
  and no errors after ten minutes, so neither lock nor matching pixel
  digests were sufficient to accept the build.
* Traced the fast clock from the PLL to the bottom bank in the device
  database. Both B550 and AA18 reached the serializers and divider via
  a global spine and two separate general clock taps. A controlled
  experiment left the entire routed AA18 circuit in place except for
  the fast clock feed. Replaced seven connections with the two direct
  PLL inputs of the high-speed network. A graph walk confirmed all four
  serializers and the divider still reach the same PLL output.
* The first post-route script changed nextpnr's live connections but
  the exported JSON still held the old routing. A pre-route reservation
  gave 522C and moved the pixel clock from spine 18 to 16, changing
  1,148 signal routes compared with the isolated experiment. Added a
  device check before routing and a narrowly checked transformation
  on the exported fast clock net. The builder now reads back the file
  that the packer actually consumes. The resulting 650B matched the
  test bitstream byte for byte. In SRAM it produced the expected
  1667CD35 desktop and six silent HDMI blanking signatures.
* B550 stayed steady on HDMI 2 with just the UART controls and no
  background disc transfers. With 650B the picture stayed steady
  throughout the desktop test with the full PC bridge and disc service
  running. Kept 650B as the desktop image. The controlled AA18 to 650B
  comparison points to the clock path. It cannot establish the electrical
  cause or guarantee behaviour on other receivers. Left 650B in SRAM
  and D863 in flash.
* The independent receiver simulated 232 scans including Flight,
  Sundiver, the return to Beacon, Control and its chime. It checked
  178,331 packets and 185,600 stereo samples. This is a digital check
  up to the serializer inputs, separate from the HDMI 2 observation.
* The portable tests passed under a directory containing spaces, but
  synthesising from the same directory failed in ABC9. Its intermediate
  command split the absolute temporary path at a space. Setting a
  relative path still expanded to the same name on Windows. Use a
  verified short alias for the build directory when necessary, falling
  back to the system temporary directory if its name is suitable.

### 28 December 2026 · Boot Beacon from flash

* Kept the exact 650B configuration that passed the HDMI 2 trial. Its
  boot ROM already checks SDRAM and asks for a PC system disc. The
  launcher can supply the desktop, compiler, game, art and documents
  without reconfiguring the FPGA. A new hardware build would have
  reopened the clock routing question without changing that sequence.
* Added a separate **Flash Beacon.cmd** so the original game installer
  keeps its meaning. Check the desktop media before allowing an install.
  The input launcher waits for both USB channels and configuration DONE,
  then uses the same board for the desktop and input. Reopening it on a
  mounted system preserves the session.
* Read the original 8 MiB twice and kept a verified local D863 backup.
  Updated all 222 sectors of the boot region. Full readback matched
  650B plus every original byte beyond the 907,418-byte boot stream.
  The FPGA restarted from flash, reported 650B and passed the RAM test
  and six silent HDMI signature checks. Replayed the install and a D863
  restore with that backup in the flash simulator. All bytes matched.
* A USB power cycle brought up the Beacon prompt on HDMI 2. Started
  **Keyboard and Mouse.cmd** alone. The log showed the five system
  transfers and the normal PC folder. The TV check confirmed a steady
  lighthouse desktop and moving pointer. Left 650B installed.

### 28 December 2026 · Start from a local disc

* The verified 650B backup showed an erased area beyond the configuration
  sectors. Reserved 384 KiB plus a trailer at 1 MiB for the supervisor,
  compiler, cartridge, two backgrounds and four example files. Kept the
  G16 memory layout so the USB and local versions run the same code.
  Kept a separate hardware target for USB. It reproduced 650B exactly.
* Routed the configuration SPI pins as GPIO after DONE. Added a 6.75 MHz
  reader and a Glimmer loader that waits for RAM and disc verification.
  Icarus accepted an initialised pair of outputs in one declaration that
  Yosys rejected. Splitting the declarations let both tools build it.
  The 55D9 layout used 9,583 LUT4s, 6,588 flip-flops and 45 of 46 BSRAMs.
  The final pixel and system clock estimates were 104.98 and 92.10 MHz.
  The HDMI route checks passed.
* Used an independent SPI model to exercise the two copies per document.
  A premature debugger assertion read the previous scan in the same
  simulator time step. Sampling after the response settled fixed the
  test. Refused writes, an interrupted program and damage to a newer
  copy all left the prior document available. A separate installation
  test expected a page-zero write despite identical first sectors.
  Changed the fixture to exercise an actual first-sector replacement.
* Backed up 650B with two matching reads. Staged 1,537 pages on unused
  flash without erasing any sector. The complete readback matched. The
  automatic reload still reported 650B. In SRAM, 55D9 read the disc
  without a PC mount. All five system areas and the four examples matched
  independent readback. The initial RGB digest was 8352994C, matching
  the JavaScript renderer with no host clock.
* In the running desktop, Forge returned 2026 for Sum.gl. Edited the
  expression, saved it locally and enabled large text. A new FPGA SRAM
  configuration cleared RAM and reloaded both changes from flash.
  Forge returned 2027. Restored the example and text size, reloaded
  again and got 2026. Both saves completed in under 250 ms. Flight and
  Sundiver launched and returned with no rejected input. The PC folder
  remained unchanged. The read-only export opened as a separate PC disc.
* Ran the board model with no ER1 commands. The independent SPI model
  observed one identification, the whole system read and 18 file headers.
  The first complete matching lighthouse was scan 134. All 13 views
  matched the instruction simulator and the HDMI receiver checked
  264 scans, 202,928 packets and 211,200 stereo sample frames.
* The first back-to-back save bench skipped alternate requests. Its
  helper returned just after the rising clock edge and dropped the
  next strobe before the controller could see it. Aligned each request
  to the falling edge and checked for a pending ticket. All eight
  files survived clearing RAM and restarting, including the empty file,
  a full 8,159-character file and generation rollover from 65,535 to zero.
  The PC recovery code independently decoded the simulated chip bytes.
* Separated document recovery from validation of the boot stream.
  A backup made after a failed boot update now yields its documents if
  the dump and disc still verify. Corrupt dumps and failed CRCs stop
  recovery. Live copies check the save ticket again after the final read.
  A clean source rebuild matched all four FPGA images and the system disc
  byte for byte.
* Proved the controller's SPI command and write address limits by
  induction. The first proof admitted an impossible zero-bit shift and
  an unmounted save fault. Included the transfer lengths and the fault
  state in the invariant. The proof then passed. Injected boot, system
  and active-copy writes each gave a failing command in the monitor.
  Rehearsed a 650B to 55D9 installation and rollback with all eight
  simulated files present. The full 8 MiB matched after each step.
* The 55D9 SRAM picture was steady on HDMI 2. With the desktop idle,
  the board still returned all six expected HDMI signatures and all four
  original documents after more than 20 minutes without a PC launcher.
  The fresh release passed 97 Python tests and the separate logic tests.
* Installed 55D9 after two matching 8 MiB reads and a fresh 650B backup.
  The saved preferences and Sum.gl were both at generation 2 in copy B.
  The disc already matched, so installation changed only 219 boot sectors.
  Every byte verified. The board reported DONE and USERCODE 55D9 on its
  own restart. The desktop, four files and HDMI signatures matched again.
  Using this backup in the simulated programmer, a complete installation
  and boot-only rollback also reproduced every byte.
  Exported all four files and preferences from the physical backup to
  a temporary PC disc and reopened it without touching the PC project.
* After disconnecting and reconnecting USB power, HDMI 2 showed the
  steady lighthouse desktop with Flash on the dock before a launcher
  was open. The four files, settings and all six HDMI signatures
  matched on the cold boot too. Started Keyboard and Mouse.cmd alone.
  The window identified the local disc and released the JTAG channel.
  With UART input running, a second connection could read all four
  documents twice without stopping the desktop. The PC folder was intact.
* The HDMI 2 check confirmed pointer motion and 02026 from Sum.gl.
  A later debugger read found the first document active and no compiler
  report, so I repeated the test through the real Tk click and F5 bindings
  on the cold-started board. The click selected slot 2. Forge read 18
  tokens, produced all five expected words and returned 02026. No UART
  reports were rejected. Reconnecting the input window kept Beacon running.

### 28 December 2026 · A cartridge for the G16

* Started from the owner's local shareware IWAD. The graphics, maps and
  effects already fit alongside the two picture buffers in 8 MiB. The G16
  has only 4,096 local words, so I put the working set there and exposed
  external RAM through a bank selector and an incrementing word pointer.
  The cartridge uses 3,918 local words and 9,682 program words. The PC
  assembles the game and prepares the media. After the load, gameplay
  continues with the PC input window closed.
* Kept collision, monster logic, weapons, triggers and the display lists in
  Glimmer. The CPU and painter share the ray hardware. Sorted intersections
  let a ray pass through several openings in a scene. The renderer stores
  four pixels down each column in one SDRAM word. Scanout fetches 320
  words into the next strip while the current one is on screen.
* A simulation with an intact frame signature still showed the wrong
  pixels. The scanout address used the wrong high bits. The two 64 KiB
  pages start at byte offsets 7C0000 and 7D0000. The 21-bit **word**
  address needs a six-bit prefix of 3E, the page bit and 14 offset bits.
  We now check the picture after the scanout and HDMI logic too.
* Restoring a snapshot would overwrite any ordinary Glimmer loop counter.
  Used two short sequences of raw G16 words to keep the counter in X
  throughout. A test fills all 4,096 words with distinct values, erases
  the RAM between calls and checks the whole result and both stack depths.
  The save slot is in SDRAM bank 11. The menu test changes both map and
  skill before restoring each of 27 checkpoints. It compares the geometry,
  sector cache and picture. The confirmation text differs on purpose.
  After 40 more inputs it compares every pixel including the message area.
  The busiest starting map had 439 objects and 201 actors.
* A partial transfer must restart at the original offset. The loader
  checks the write cursor, then uses a separate read command and CRC-32.
  A failure retries at a lower debug clock. Tested a short write, corrupted
  readback and an interrupted USB transfer. D16 has no flash pins.
* Walking the whole episode exposed two progression failures. The trap in
  Central Processing needs the doors for specials 16 and 76 to reopen
  after 600 game ticks. The ending in Phobos Anomaly needs the type 11
  floor to leave the player alive at 10 health so the exit can trigger.
  The recorded route reaches both by playing the game, including the
  fork through the secret level. The recordings contain only controls.

### 28 December 2026 · Playing and checking all nine maps

* Ran the complete route on the Tang in image 4B46 with a USB report
  paced by each new game frame. All 11,088 frame-store signatures matched
  the simulator. The board took 588.6 seconds, averaging 18.84 fps.
  Of those frames, 8,619 took three 60 Hz scans, 2,169 took four,
  242 took two and 58 took five. The last state showed no bosses and
  10 health. The 603-frame Hangar route on E863 took 29.2 seconds and
  carried 87 health and 28 bullets into Nuclear Plant.
* Checked the recordings against the hardware signatures again with
  SHA-256 over consecutive little-endian 32-bit words. Kept just those
  two digests in the source alongside the input recordings. The release
  includes the generic circuit. Generated media, local HTML, photographs
  of the game, the WAD and generated cartridge files stay out of the ZIP.
* For the CPU, recorded the I/O transactions of the instruction model,
  ran the synchronous RTL with its own fetch and data phases and evaluated
  the NAND equations on each retirement. Computing 64 independent trials
  in the bits of a host word made all 509,295,600 transitions practical.
  All 58,984,986 device transfers and 11,088 processor-state comparisons
  passed. A separate short run drives a NAND machine directly, including
  save and load. These tests have different coverage from a real TV.

### 28 December 2026 · Following a whole-screen interruption

* On HDMI 2 the owner could play and hear the pistol and doors. Both sound
  and picture briefly disappeared during play, even with matching internal
  pictures. E863 kept the link monitor and allowed timing changes at
  vertical blank. Moving the data islands from profile 8E to 86 reduced
  how often the owner saw the problem. It did not eliminate it.
* Compared the physical clock networks. In E863 one direct PLL branch
  served the divider and another served the four serializers. CA6D uses
  one HCLK input for all five. Checked each edge in the device graph and
  the final routed net and clock selection on all four serializers. Only
  43 configuration bits changed. The clean build was byte-identical to
  the image loaded in temporary SRAM. The loader requests held profile
  86 and checks both the mode and audio bit before starting the game.
* The estimated clock limits on this layout are 73.17 MHz for the 27 MHz
  system and 106.75 MHz for the 74.25 MHz picture. The design uses 10,020
  LUT4s and 41 of 46 block RAMs. Those estimates do not cover the cable,
  analog signal or TV receiver. The owner's HDMI observations are a
  separate acceptance test.

* Checked the input path from the 27 MHz pin to the right PLL against
  Beacon 650B and 55D9 in the device database. Both it and the pixel
  paths to the four I/O blocks were identical. The clock pair at X23
  can use high-speed output 0 or 2. All three data pairs can use 1 or 3.
  A single output wire cannot reach all four. CA6D joins the branches
  at their input. For the device limits and board connections see the
  [Gowin switching tables](https://cdn.gowinsemi.com.cn/DS226E.pdf#page=47)
  and [Sipeed HDMI pin assignment](https://github.com/sipeed/TangNano-20K-example/blob/main/hdmi/src/hdmi.cst).
* The longer Hangar test streamed one neutral frame and 603 control
  frames through RTL. The receiver checked 1,347,473 HDMI packets,
  1,402,400 stereo sample pairs and 1,613,721,600 active game pixels.
  The system read 66,153,715 SDRAM words and wrote 8,963,999. Kept
  only three reference frames at once so a full episode does not
  need several gigabytes of temporary images.
* A full episode lasts longer than the signed 32-bit cycle counter in
  the test SDRAM. Widened the simulation clock and refresh timestamp to
  64 bits. Also made the receiver acknowledge the link before boot, check
  every USB report and predict each mixer memory request from the effect
  commands. If an effect arrives partway through mixing, the reference
  considers whether that voice has already fetched its sample.

### 28 December 2026 · Testing from a clean archive

* The GPU test passed in the development folder but failed after extracting
  the release into an empty directory. Verilator reported that the horizon
  and reciprocal ROMs were missing. Synthesis had left them in the main
  build. Moved their generation ahead of the standalone GPU test and added
  a specific diagnostic for either missing table. The bitstream embeds
  both tables and did not need a change.
* The inspector originally sampled just SHOW during play. Added a switch
  for continuous operation on the NAND network. Its OUT, PUT and SHOW
  pins now control the cartridge directly. Small batches yield back to
  the browser between instructions. The test disables the instruction
  interpreter, stops partway through a frame, steps a gate instruction
  with propagation delays, finishes the frame and switches execution
  mode during another frame. Both resulting pictures must match.

* The next clean extract passed the unit tests, menu and checkpoint tests,
  both recordings, browser logic, processor checks, standalone GPU and
  26 complete system cases at each of 86, 87, 8E and 8F. The browser
  logic test runs the bundled scripts with a simulated DOM and clock.

### 28 December 2026 · Returning to the desktop's HDMI timing

* CA6D still dropped both picture and sound on HDMI 2. The owner saw
  interruptions with 86, with two packets per line at 87 and with no
  audio packets at all in video-only mode. The audio schedule alone
  could not explain the failure. Moving the clock divider onto the data
  lanes' high-speed branch in 4A6D also left occasional interruptions.
* The owner reseated the cable and reported a steady Beacon desktop.
  The desktop editor was marked changed. Before leaving it we took a
  local recovery copy, then checked the editor text again against both
  the copy and the saved file. All three matched. The text stays local.
* Tried the left PLL with C274 at 720p60. That produced an almost
  continuously black TV even though the game kept responding over USB.
  A separate 576p50 experiment passed the receiver on the bench. We
  kept the TV at 720p because the owner wanted Beacon's working timings.
* Compared the **actual routed nets** of E863 and Beacon 55D9 in
  nextpnr's device database. They use the same 27 MHz input path, PLL
  settings, 74.25 MHz pixel and 371.25 MHz serializer feeds, all 30 data
  paths, launch clocks, serializer resets and differential output settings.
  All 89 comparisons matched. The 90th, the route from PLL lock to divider
  reset, differs at startup. An experimental 16B0 layout matched all 90
  offline. There was no reason to replace a working session to try it.
* Returned to E863 on the same cable with Beacon's normal 8E schedule.
  All six quiet HDMI signatures agreed. The owner confirmed steady
  picture and sound while playing on HDMI 2. The cable had also been
  reseated since the earlier E863 run, so this test cannot identify
  a single cause. Keep E863 and 8E as the defaults. Compare the other
  clock tree only on explicit request. Startup flash stayed at 55D9.
* A fresh synthesis and seed 2 route produced the same E863 bitstream,
  byte for byte. The build now traces the paths above in the device
  database and checks all 90 before packing. At game frame 10,940 the
  live board had accepted 7,178 input reports and rejected none. The
  six quiet signatures still matched with no missed strip deadlines.

### 28 December 2026 · Testing other ways to play

* The recorded route finishes without dying. A separate trial using
  ordinary controls and seeded turns crossed a 16-bit tick rollover,
  with 116 deaths and returns to play. Added a reproducible version to
  `d16/skills.js --endurance` after its 27 checkpoint tests. Starting
  from that different machine state, it checked 67,686 more frames,
  81 saves, 80 load requests, 115 deaths and 115 respawns. Maximum
  occupancy was 1,578 of 2,048 segments and 49 of 64 intersections.
* On Windows a direct write to the existing ZIP once failed. The
  packager now builds beside that file, checks every member, then
  replaces it. Injecting a one-bit error into the readback of cart.fs
  left the previous ZIP intact. A clean repeat matched byte for byte.
  A checkout into a path containing spaces recovered E863 from the
  release and rebuilt identical local media, program and browser page.

### 28 December 2026 · A cartridge slot on Beacon

* The two earlier images both used most or all of the block RAM. A second
  CPU and a second full display pipeline would not fit. Kept one G16,
  its instruction and work stores, one SDRAM arbiter, one serializer and
  the 720p60 audio transport. The Vesper stereo effects and D16 mixer
  share the sample bridge. A tag in a spare low bit distinguishes PCM
  from an effect request. The HDMI sample clock never switches.
* The desktop now stores cell pages in SDRAM and prefetches rows. Nine
  2K × 9 memories change roles between the desktop and the cartridge.
  During a return they refill with Vesper tiles, glyphs and Beacon
  icons from the mounted system. Both displays reuse the same line store.
  This fits 46 of 46 block memories, 15,318 LUTs and 6,925 flip-flops.
* A flat 6 MiB game plus the original system, documents and new desktop
  would overrun the chip. A one-word presence tag per 4 KiB lets the
  hardware generate empty pages without reading them over SPI. The
  cartridge occupies 4,505,600 bytes including the program and checksum.
  The second system starts at 290000 hex and the cartridge at 300000.
  The old media is intact. The [layout and procedure](dock.md) explain
  why a boot-only restore can keep later file edits.
* At first the streamed cartridge passed CRC but frame one was 9395C296
  instead of E27F9B42. Inspection was stealing the memory port during
  a stalled local operand fetch after a cartridge write. Holding the
  operand for the full stall fixed the sprite list. A separate receiver
  check needed to sample the PCM stream on its valid edge and strip the
  transport tag. The final receiver decoded 598 scans and 478,400 stereo
  samples, checking game pixels and all 4,096 local words at 11 successive
  frames per launch. The fault test rejected a corrupted page and still
  passed undo and a subsequent Sundiver launch.
* AB3B routed at 81.52 MHz for the 74.25 MHz display and 73.05 MHz for
  the 27 MHz system. All 89 running HDMI route checks matched 55D9 and
  E863. The divider's startup reset path differs. An offline FTDI model
  exercised preparation, install and rollback with the actual media.
* Backed up the physical 8 MiB twice and checked the copy on disk.
  Prepared 19,130 blank pages with no erase. The complete readback
  preserved the boot image, disc and document region. The SRAM test
  produced lighthouse FFE2099A. The read-only inspector initially treated
  an empty probe reply as a changed document. It now retries an empty
  response and requires the 44A1 tag and matching address for every word.
* On the Tang the input bridge clicked D16 and saw E27F9B42 in 6.229 s.
  The menu returned to the desktop. F4 reached the same picture in
  0.095 s and F12 returned. Both runs exercised sound, map, checkpoint
  and reload. The mounted files, editor buffer, preferences and save
  ticket agreed before and after. The test used JTAG for observations,
  with all actions through the same UART as the input window.
* The first F4 code was 24, which was already Ctrl+X. Assigned the
  unused code 30. The new binary differs in one instruction byte and
  four CRC bytes. The controller tests now check the full shortcut
  table for collisions. The desktop test cuts the whole selection and
  undoes it before switching. A two-launch rerun decoded 612 complete
  HDMI scans and 489,600 sample pairs. The fault case decoded 544 scans.
* Ran the same desktop and game ROMs on separate instruction and NAND
  machines. Their memories and CPU state agreed after both hand-offs
  across 1,485,125 instructions. The NAND test also checked selected
  game frames against the Verilog fixture, including the pause menu.
* The desktop counted two rejected reports after the first F12. To
  avoid trailing game reports, paused transmission during that hand-off and
  coalesced idle updates while preserving taps and every mouse delta.
  This is a PC bridge change. It leaves the FPGA and stored media intact.
* Added the Vesper sample tables to the HDMI receiver test. Sundiver
  played 3,226 nonzero stereo pairs after D16. A new Sum.gl compilation
  reused the cartridge workspace. A third launch correctly re-read the
  cartridge before the same first frame. This sequence checked 1,028
  complete HDMI frames, 822,400 stereo pairs and 22 SPI transactions.
* A separate NOR fixture allowed a single simulated Sum.gl save after
  returning from D16. It checked five sector erases, 64 data pages, a
  complete readback, then one commit page. The saved bytes matched the
  editor and CRC CD28E23C. The test completed 588 full HDMI scans.
* Added an optional local browser build. The game and desktop reuse
  the same G16 and 8 MiB. Exchanging the two protected regions during
  the hand-off allows the existing raster model to use linear addresses.
  The browser test compares all 1280 x 720 pixels of 11 frames and all
  of local RAM. The NAND run now also uses one processor per machine.
* Ran all nine maps through the combined instruction model. The route
  executed 509,340,941 G16 instructions in the game. Comparing against
  the previous physical cartridge recording, 11,083 pictures matched.
  Frames 2 through 6 showed the updated pause menu. F12 returned to a
  modified document and undo still worked.
* On HDMI 2 the first desktop was steady but the TV went mostly black
  after launching D16. The game kept executing with no internal errors
  and had accepted 4,915 reports. F12 from the PC window failed. Sending
  F12 on UART B returned at once. Found a difference between the two
  input windows. On Windows Tk uses the Mod1 bit for Num Lock. Reused
  Beacon's platform-specific test and exercised F11, F4, movement and
  F12 through the actual Tk handlers against the Tang with this bit set.
* After a fresh verified backup, corrected the F4 collision in the
  second desktop's two affected sectors. All 8 MiB verified. Four
  physical launches and returns took 6.243 s cold and about 0.103 s
  warm. Files, preferences, editor contents and the save ticket matched.
  These internal measurements cannot establish what reaches the TV.
* 2549 keeps the bar comparisons out of the TMDS colour path, constrains
  the divider release to E863's exact path and brings back the serializer
  monitor. The diagnostic requests use 5Dxx and 5Exx because ADxx and
  AExx are live document addresses on the combined machine. Pixel timing
  rose to 90.95 MHz against a 74.25 MHz requirement. Verilator decoded
  618 full scans and 494,400 sample pairs. The physical board matched
  all six silent 8E schedules on both the desktop and the game.
* The HDMI test already covered sync and data islands. To check active
  video too, independently expanded each idle opening picture to 1280 x
  720 in the reference model. The displayed scan can lag the latest
  game page. Checked both sets of signatures and required each pair to
  coincide at least once. On 2549 all six pairs appeared in 420 samples
  spanning 82 game ticks. No unexpected active picture was sampled.
  These checks stop at the FPGA side of the physical link.
* A longer RTL run with the original combined circuit followed 603
  game frames into level two and returned via F12. The receiver decoded
  2,316 scans and 1,852,800 stereo pairs. It saw 905,934 nonzero pairs
  by the time the game quit. The modified text, undo and Sundiver passed.
* Tried a separate build, B4E9, with a two-button exit. My first short
  press test started with Back to Beacon selected. Either action button
  confirms that choice immediately. Moved the test back into the level
  first. A short press kept playing and a sustained chord quit, with
  686 HDMI scans and 548,800 stereo pairs checked in simulation.
* Reconstructed the corrected staged image from the original backup
  and the two local volumes. Its full SHA-256 agreed with the hardware
  readback. On a simulated cable, both candidate upgrades and boot-only
  restores reproduced all 8 MiB with zero further data staging writes.
* Made a return key wait for the change of UART mode. The first request
  is immediate. Only a continuing game heartbeat permits up to two
  retries, spaced 300 ms apart. An initial version also delayed the first
  request after a gap in status reports. A test caught that regression.
  The hidden window now passes both a normal F12 and an F8 with the first
  return report deliberately discarded. The browser checks Esc release
  and F1 recapture before moving and firing.
* Repeated the 603-frame hardware run on the exact 2549 design. The
  game signatures, 905,934 nonzero sample pairs, 2,316 complete scans
  and restored desktop all matched the first run. The checksum fault,
  save after gameplay and three-launch rebuild tests also passed on
  2549. On the real Tang, the game still had its expected opening
  picture after 49,334 idle ticks with no reported scan or input errors.
* The input window never opened JTAG for a resident machine, but the
  launcher still required programming channel A to be available during
  device selection. Gave input its own UART B selection step, still
  refusing ambiguous devices. Tests exercise the complete launcher
  with a busy or missing A, and reject a busy B. Flash setup and the
  older loaders keep the paired-device checks.
* The owner confirmed F12 worked on 2549 but D16 still went black on
  HDMI 2. Switched to B4E9 in SRAM. The input-only launcher detected
  the Tang automatically. A cold launch took 6.236 seconds and a
  warm launch 0.103 seconds. The TV lost both sound and picture. Moving
  the audio packets to the later 86 schedule still left it mostly black.
* CFEE parked the unused desktop cell generator and sprite line builder
  on a blank coordinate during D16, preserving sync. A diagnostic can
  replace the RGB pixels with solid blue until cancelled or the game
  quits. Its two-launch RTL run passed 624 scans and 499,200 stereo
  samples including the blue field and recovery. The TV still dropped
  out with the renderer running behind a constant colour. That weakens
  an explanation based only on the colours in the game.
* Traced two settings outside the clock route comparison. The stock
  packer chose 2.5 V for both banks with only differential outputs.
  [Sipeed's HDMI constraints](https://github.com/sipeed/TangNano-20K-example/blob/main/hdmi/src/hdmi.cst)
  specify LVDS25 with BANK_VCCIO at 3.3 V. On the
  [board schematic, page 6](https://dl.sipeed.com/fileList/TANG/Nano_20K/2_Schematic/Tang_Nano_20K_3850_Schematics.pdf#page=6)
  U4 and U11 supply VCCO_4 and VCCO_5. The physical rails are fixed.
  Made a process-local packer adapter specific to these four LVDS
  pairs. It refuses different pins or any single-ended output in those
  banks. Packing the same CFEE layout gave CBCE. Only two configuration
  bits changed, at columns 5 and 3370 of one row, plus the row CRC
  and the image checksum. The picture still went mostly black in D16.
  Matching the board description was insufficient to cure the link.
* CBCE in video-only mode also disrupted the desktop. Restored normal
  8E HDMI with sound, then tried a second HDMI cable. The owner saw the
  same problem. A clean synthesis and route reproduced CBCE byte for byte.
* Kept CBCE's exact placement and routing for 38BF. Selected the low-noise
  [LVCMOS driver setting](https://www.gowinsemi.com/upload/database_doc/10/document/5b5af19f42f42.pdf#page=19)
  for just the 54 data, command and address pins of the on-package SDRAM.
  Both the 27 MHz memory clock and HDMI outputs were unchanged. Apart
  from checksums, only 54 bits differed. On the Tang the memory test
  passed, both launches took 6.233 s and 0.103 s, and both exits
  restored the editor with no changes to saved files or preferences.
* On the second cable 38BF had a steady desktop but D16 still lost the
  picture. The larger editor text was Beacon option 32, which F2 toggles.
  Unlike document saves, this setting is automatically committed after
  two seconds without a file-save ticket. It was still enabled after
  restarting in EA45. Keeping the old SDRAM settings avoids an
  unnecessary change to the memory interface.
* Designed two timed holds at the G16's end-of-frame wait. The first
  holds a complete picture with the usual SDRAM scan reads. The second
  scans constant blue with the reads off. HDMI timing, audio, input,
  refresh and the button exit stay active. The first test expected
  the RAM to go idle immediately. Two still-playing effects accounted
  for 1,104 reads in 50 ms. Wait for pending samples to drain before
  checking three complete scans with no reads.
* EA45 passed 699 full simulated HDMI scans and 559,200 stereo samples.
  On the real Tang we held a game view for 25 seconds, then a plain
  blue field for 25 seconds. Both intervals produced 112 matching
  observations apiece. After release all six opening views agreed at
  320 by 180 and at 1280 by 720, and all six silent packet signatures
  agreed in mode 8E. Repeated the sequence twice on request. The
  owner saw both holds steady and black intervals when live play
  resumed. Ordinary scanout alone did not trigger the loss. Work by
  the CPU, renderer or memory system is a better lead than game colour.
* Restored the original editor size with F2 at the owner's request.
  Observed the automatic preference commit, then compared all four files
  and display preferences with the original backup. An initial diagnostic
  treated the two-part file snapshot as though it also returned a ticket.
  Corrected the check. All four documents, the open editor and the
  initial lighthouse picture matched. The size survived the next load.
* Measured 1.136 to 1.144 million clocks in a typical opening frame of
  EA45. A 20 fps cadence allows 1.35 million at 27 MHz. BFAD holds
  the shared read word between SDRAM samples, disables the nine unused
  pixel-side reads during gameplay and isolates four multiplier inputs
  outside the visibility pass. The digital link passed 624 scans,
  499,200 sample pairs and both exits. On the physical board it launched
  in 6.232 seconds from flash and 0.104 seconds from RAM.
* Separate tests on CFEE's logic passed the button exit, a recompile
  followed by a third launch, a corrupted stream and a post-game save.
  The save committed the same CRC CD28E23C and recovered the editor.
  The first forwarded clock experiment also passed 634 scans in RTL.
  It varied the clock lane's 50 percent duty word by one serial bit
  in each direction during vertical blank with the PLL unchanged.
* Added a one-word texture cache in a trial and separated segment
  pipeline advances by a clock. Only addresses within the same column
  may hit, and the G16 is waiting at SHOW during that interval. In each
  run of the eleven test frames, 315,282 of 660,579 texture accesses
  reused the previous word. The two launches passed 620 complete HDMI
  scans and 496,000 sample pairs. A longer trip into level two is a
  separate check for the changed render time.
* The TV still dropped out in BFAD. Small graphic defects were also
  visible. A visible fault and a correct digital picture before the
  transmitter can coexist. The display test needs both checks.
* Tried a read-only HDMI monitor in 4D16, based on 5C97. The only
  additional outputs are open-drain DDC. No display settings are
  changed. Checked both data inputs tied to ground in the packed I/O
  cells. Icarus simulated the EDID header, link status, clock stretching,
  failed requests, an occupied bus and recovery. No EDID address
  acknowledgement arrived in 54 attempts at the desktop and 90 during
  play. The absence of a response does not establish anything about
  the error rate. The primary evidence remains the physical TV test.
  See [Sipeed's wiring, sheets 2 and 4](https://dl.sipeed.com/fileList/TANG/Nano_20K/2_Schematic/Tang_Nano_20K_3921_Schematics.pdf)
  and the [Linux HDMI SCDC register definitions](https://github.com/torvalds/linux/blob/master/include/drm/display/drm_scdc.h).
* Added a browser regression for F2, launch and return. Checking the
  previous editor size on either side of the hand-off passed. Added
  a repeatable renderer regression using 189 ray and visibility cases,
  925 ordered hits and 131 views. Both standalone reference files
  stayed identical. The local resident runs matched all 7,545,600 pixels.
  BFAD used 8,258,339 memory reads and 111,718,147 clocks in the
  renderer test. The cache and spaced segment steps of 5C97 reduced
  those totals to 3,396,940 and 96,531,740, but 34 views got slower.
* 4D16 held the picture with zero blackouts in the owner's test. A few
  short vertical lines remained. A slower DDC query did not yield an
  EDID response either. With the game at its opening view we sampled
  8,500 pairs of picture signatures across 790 ticks in 39.44 seconds.
  All six pairs of expected sets matched and there were no outliers.
  The frame counter recorded 1,058,078 to 1,067,264 clocks. Both hashes
  precede the electrical link. They cannot rule out receiver errors.
* Tested dividing the field of view into one, two, four, eight or sixteen
  groups. Including the cost of rebuilding the ordered segment list,
  eight groups gave the fewest comparisons on the test views. Reject
  only when both endpoints lie outside the same edge, with slack for
  the fixed point ray steps. Each group covers exactly 40 columns.
  We checked 8,927,720 discarded segment tests for positive crossings
  and found none. Query rays still process the full geometry.
* 1A9F passed 3,141 ray and visibility cases, with 15,165 ordered
  intersections matching the software model's complete lists. The
  72 groups in the nine opening views visited 296,640 segments versus
  1,864,320. Across the 131 renderer cases every pixel matched and
  each case was faster than BFAD. Totals were 3,396,940 SDRAM reads
  and 80,913,480 renderer clocks. These are isolated costs, excluding
  the G16 and arbitration. The first view updates at 20 Hz. A swap
  can happen on any vertical blank once rendering finishes.
* The previous cache implementation passed 603 recorded game frames into
  level two and returned to the edited desktop in Verilator. The new
  grouped renderer passed both starts and exits in 620 simulated HDMI
  scans. On the Tang, 1A9F loaded in 6.209 seconds from the staged
  cartridge and 0.087 seconds from RAM. The menu and F12 both worked.
  Files, preferences, the save ticket and the editor compared equal.
* On 1A9F, 8,500 live samples spanned 785 game ticks in 39.25 s. All
  six opening pictures matched on both sides of the scaler. The
  observed cost was 1,051,850 to 1,061,101 clocks. All six silent
  packet schedules matched. This small improvement on the first view
  is consistent with the isolated renderer getting larger savings on
  more complicated views.
* Instrumented the reference raster in a private test copy and checked
  the filled flag of every visible game column during the recorded
  episode. None had missing pixels. All 11,088 signatures stayed
  identical. This check detects unpainted spans, but it cannot exclude
  a wrong colour or a problem downstream of the renderer.
* Checked all 1,024 headings at each column. All 327,680 ray directions
  had a positive dot product with the view direction. The maximum sum
  of absolute rounding errors was 2.53125. With four times that error
  and eight units for truncated products the guard needs at most 18.125
  units. We retain the 32-unit guard. Adding the bound check to the ray
  test left the simulation input file identical.
* Added an independent 720p reference for the entire recording. There
  were 9,453 distinct full-colour picture signatures. The on-board
  replay sends just the usual keyboard and relative turn reports. The
  optional verifier uses the debug connector to read the GPU signature
  at each page flip and the completed scan at the following flip.
* An isolated RTL run stopped at time zero because the copied fixtures
  lacked the eight-voice reference. Added the generated voice table to
  that private test folder. Both-button return then passed 684 scans,
  547,200 sample pairs and the editor and Sundiver checks.
* Ran 128 unit tests, the keyboard window with Num Lock and a dropped
  return packet, and the combined browser simulator. Rehearsed installing
  and restoring 1A9F with the verified local images on the virtual cable.
  All 8 MiB agreed after the round trip. Verified a private trial ZIP in
  both an extracted folder and a clean checkout with no build directory.
  No WAD, game media, local recording or flash backup went into it.
* On the physical 1A9F, 22,603 opening game ticks had elapsed without
  a memory error, late scan or rejected UART packet. The 603-step input
  replay then visited level two. All 603 indexed picture checks and 603
  complete 720p checks agreed with the independent model. We observed
  54 sound events and F12 restored the editor and files. The replay
  interval was 24.08 seconds, including the neutral reports to drain
  the picture pipeline. That is about 25 updates per second over this
  route. The opening view's 20 Hz cadence is not a general limit.
  The separate 603-frame Verilog replay returned after 1,989 full
  HDMI scans, 1,591,200 sample pairs and 21 SPI transactions. Rebuilding
  Sum.gl and loading the cartridge again took 22 transactions in the
  third-launch test. The dirty editor, undo and Sundiver checks passed.
* The full recorded episode completed on the earlier 2549 Verilog
  design. All 11,088 picture signatures matched. The final frame was
  7E935311. We decoded 35,859 HDMI scans and 28,687,200 stereo pairs
  in the run including startup, F12, the restored edit and Sundiver.
  That run predates the 40-column grouping. It is a baseline for the
  revised renderer. In the 1A9F fault test, the cartridge CRC rejected
  an injected bit error and the desktop, undo and compiled image survived.
* Extended the independent HDMI receiver to check a full RGB picture
  at every game step. One neutral input lets the last frame finish
  scanning before F12. All 603 game signatures, decoded 720p signatures
  and internal analyser values agreed, ending at A7E0725C as on the
  physical 1A9F. The extra step accounts for two additional scans in
  this run, 1,991 scans and 1,592,800 stereo pairs in total.
* Saved the edited example on the simulated NOR after exiting on
  1A9F. The five sectors and 65 programs produced CRC CD28E23C. The
  physical test did not touch the documents. Rebuilt the separate
  E863 renderer test as well. Its original ray and frame fixtures
  stayed identical and all 806,400 pixels matched.
* Played the complete nine-map route through the keyboard port of
  the physical 1A9F. The first version of the test had only covered
  603 frames. This run lasted 474.38 seconds. All 11,088 indexed
  game signatures and all 11,088 full-colour 720p signatures agreed.
  The final 720p signature was DF6E2A12. The Tang recorded 2,071 sound
  events. F12 restored the same document, file snapshot and save
  ticket. We repeated F11, F4, movement and F12 with Num Lock on in
  the Windows input handler. The owner saw the automated run on HDMI 2.
  The normal controls window was closed during playback because the
  recording used that UART. We reopened it on the opening view.
* A clean second build of 1A9F reproduced the same bitstream
  (SHA-256 starts b62879163b12). All 638,668,800 pixels in the long
  Verilator run matched the 1A9F reference. The owner still saw
  broken vertical lines, about two at a time. That report exposed
  a fault shared by the hardware and the reference.
* Sampled the stationary game for 30 seconds. The analyser saw 9,646
  reports across 601 game ticks with three repeating native signatures
  and three repeating 720p signatures. Restoring the G16 working RAM
  reproduced all three. In Hangar at (556, 2107), heading 33, column
  276 filled a strip beneath a pillar with the wrong floor. Segment
  409 was at 614.98570 units and the nearer opening 412 at 614.57762.
  Rounding both down to 614 put the solid wall first in map order.
  The floor came from sector 8 instead of sector 7. The revised order
  fixed 77 pixels in columns 209, 210 and 276 of that one view.
* Kept sixteen fractional bits for sorting display intersections.
  The painter still gets the original integer texture coordinate and
  distance. Collision and weapon queries keep their old timing and
  results. The wider table initially needed 48 of 46 block RAMs.
  Moving just the 64 by 57 bit list to distributed RAM brought usage
  back to 46. The first corner fixture also needed the camera direction
  registers as well as its position. Added that regression to the
  ray tests and made it view 132 in the pixel test.
* Replayed all nine maps with integer ordering, 16 fractional bits and
  an independent unrounded sort. The new order matched the unrounded
  sort at every pixel. Compared with 1A9F, 98,272 pixels changed on
  1,815 frames. Of 3,801 changed columns, 649 changed by at least 50
  pixels. The old path still reproduces the E863 and 1A9F baselines.
  All 11 short-test RAM snapshots matched 1A9F byte for byte. The
  separate NAND run covered 1,485,125 instructions and the two-launch
  RTL run checked 620 HDMI scans and 496,000 stereo sample pairs.
* 1211 kept the same ROMs, disc contents and 8E HDMI schedule. The
  placement report reached 91.73 MHz on the 74.25 MHz path. The
  independent rebuild reproduced the bitstream starting 55288857.
  Compared 142 invented wall intersections in Icarus and JavaScript.
  Display rays distinguish 1/8192 of a unit, ties keep map order and
  game queries retain the earlier integer sort. The recorded route
  used at most 51 of the 64 slots and the painter reached at most 29.
* Saved the Hangar test position before the reset. An initial recovery
  test failed because the simulated input poll replaced the pending
  F9. Injecting the restore at the G16 input boundary fixed it. The
  final position check detected movement while the controls closed.
  Saved and verified the newer position as well, then returned by F12.
  These are private browser backups. No changes to the cartridge.
* The Tang loaded 1211 in SRAM and reported the original lighthouse.
  The first click loaded D16 in 6.218 seconds and F4 took 0.086 seconds
  on the second launch. Fire, map, RAM save and restore, menu exit, F12
  and the comparison of all files, editor and preferences passed.
  The owner confirmed that the strips had gone. The desktop was good,
  but the game lost HDMI occasionally. This ruled 1211 out for startup.
* Stopped the physical replay at picture 2,647. The game signature
  matched. The 720p reading 06DD6884 was for picture 2,648, one ahead
  of the expected 1A431157. We had discarded the preceding observation
  so cannot claim a pass. A late poll can cross a second scan at 60 Hz.
  Keep that last observation and require proof of both checksums on
  the exact preceding tick plus the correct new scan if this happens.
  Tests cover rollover, wrong images, wrong ticks and missing reports.
* The owner's input window was unavailable during automatic playback
  because they share UART B. Ended the second run during level two
  and returned control immediately. Verified rising input counts with
  zero rejected packets. Leave the long tests on the simulator while
  the owner is playing. The virtual cable verified an upgrade and
  rollback across all 8 MiB for 1211.
* Compared the implemented memory locations. On 1A9F the nine blocks
  for segment tests were on row 27. On 1211 five moved to row 45
  close to the serializer edge. Both scan buffers moved the other way.
  The dedicated clock route and all 30 transmitter data connections
  still matched. Testing placement separately from the depth change.
* With 46 location constraints, the final netlist matched 1211 exactly
  after removing those constraints. The output packer verified the same
  89 HDMI settings and paths. Read back every memory site against 1A9F.
  The 74.25 MHz path was estimated at 91.22 MHz. In the region from
  X19 to X42 below row 41 the number of GPU cells fell from 503 on 1211
  to 16 on 3E3B. The 1A9F reference had 264. Cell counts describe the
  placement. They cannot measure signal integrity.
* Loaded 3E3B temporarily at a clean desktop. The normal input test
  accepted a report. Reopened the keyboard window immediately, without
  a recorded game. The virtual cable installed and restored this exact
  boot image with both 8 MiB comparisons passing. The portable trial
  passed 371 member checks, fresh extraction and source checkout tests.
  No local WAD, generated game volumes or private pages were included.
* Verilator checked 603 revised game pictures and 720p scans, F12
  and 809,232 nonzero PCM pairs. Including the desktop checks there
  were 2,019 scans, 1,615,200 stereo pairs and 21 SPI transactions.
  The button run took 684 scans. Recompiling and loading a third time
  took 1,029 scans and 22 SPI transactions. The corrupted cartridge
  returned safely and completed the 550-scan test.
* In a separate prototype moved the side test into the spare clock
  between segment advances. New inputs reach the two determinant
  multipliers only for a possible crossing. A local Icarus counter
  measured 6,662,698 output bit changes in the original pair and
  753,875 after isolation across the same rays. These counts describe
  two outputs. Board power remains unmeasured. All 132 views
  and 85,777,908 clocks still matched. Added a stress test in that
  prototype with 65 intersections. Once the list is full, the original
  sorter compares the incoming depth with slot 62 instead of 63.
  Reading slot 63 one clock earlier restores the correct tail. The
  nine-map recording never filled those slots.
* Two placements of the second prototype stalled with all memory sites
  fixed. Stopped those two processes after several minutes on a single
  iteration. Trying bounded placement attempts and lower placement
  density. Also tried disabling the 16 program RAM blocks at a stalled
  SHOW. An unconditional write beside a gated read left all 16 enables
  tied high in the synthesized circuit. Giving a write priority over
  the read made the common enable visible in all 16 blocks.
* A clean build reproduced 3E3B. The owner still saw occasional HDMI
  blackouts in the game, so memory placement alone was insufficient.
  The desktop was clean with the controller connected and no UART errors.
  Left 55D9 in the startup area. The revised renderer in 1211 and 3E3B
  matched every one of 638,668,800 pixels in 11,088 views. The isolated
  model counted 316,416,872 memory reads and 7,997,540,916 clocks.
  The post-return save also passed with 586 scans, 468,800 audio pairs,
  five sector erases, 65 page programs and the expected CD28E23C.
* The lower-activity design passed two launches and both exits in the
  full system model with the new program memory enable. Checked that
  all sixteen program blocks shared that enable after synthesis.
  A trial with movable memories and a bound on placement attempts
  failed to place a register in the HDMI encoder. Placing all 46
  memories and 27 multipliers put the router within reach. The first
  attempt missed 93 helper cells which nextpnr adds after synthesis.
  Assigned their matching sites in the pre-placement script and checked
  the complete synthesized circuit against the simulated variant after
  removing only the location attributes.
* EDFB placed and routed. Verified 46 memory sites, 27 multipliers
  and all their component sites. The multiplier leaf names varied after
  synthesis, but the set of occupied sites matched 1A9F. The timing
  estimates were 99.71 MHz on the pixel path and 58.36 MHz on the
  27 MHz system path. The existing 89 HDMI checks and divider startup
  check all passed. Verified the same desktop and cartridge bytes,
  a clean editor and no modal dialog before the SRAM load. The Tang
  accepted the neutral UART report and the interactive pad reopened.
  The original startup image remains in flash.
* The new isolated renderer matched all 11,088 recorded frames across
  nine maps, with the same 316,416,872 reads and 7,997,540,916 clocks
  as 1211. The SHA-256 over corrected frame data and the 509,340,941
  G16 instructions also matched. A separate check on 3,548,160 columns
  found 26,380 pairs where a depth tie would favour the farther
  surface. Twelve fractional bits still left one such pair. Kept
  sixteen. An order change only affects the display if both surfaces
  reach the same pixels.
* Verified the button exit over 684 scans and 547,200 stereo pairs.
  All 130 unit tests, the browser hand-off, Num Lock, F8 and recovery
  after a deliberately lost F12 passed. Rehearsed EDFB installation
  and rollback against 8 MiB of local data. A fresh portable extraction
  and a source-only checkout reproduced the volumes and all launcher
  cancellation paths. Checked 372 public members and their hashes.
* Tried an earlier reject at the integer boundary of division. If a hit
  is strictly beyond the opaque distance limit no fractional bits can
  rescue it. Keep ties. Also clocked the overlay and material tables
  only on use. Declaring draw_done after its first use worked in one
  tool and failed in Verilator. Moved its declaration forward. Of 132
  views, 100 were quicker and 32 unchanged. The same 3,440,981 reads
  produced identical pixels in 82,554,741 clocks instead of 85,777,908.
* Recorded those read addresses locally, with no texture bytes. Tested
  direct mapping with several sizes and ways of combining address bits.
  For 256 slots, XOR of bits 7..0 and 15..8 gave 1,179,568 hits versus
  1,012,251 with just the low bits. The overlay pair already uses two
  block RAMs, each with room for more than 128 rows. A prototype uses
  rows 256..511 for full address tags, validity and data. Clear at
  every SHOW and bypass framebuffer writes. The first test had broken
  the independent GPU test harness by renaming two port pins. Preserved
  the public interface and separated internal completions from SDRAM
  responses. Simulation reproduced the predicted hits exactly. All 132
  views were quicker, at 2,261,413 reads and 78,814,353 clocks. The
  same two physical memory blocks sufficed. This does not measure HDMI
  stability or board current.
* The same logic as EDFB also passed the rebuild test after the G16
  compiled another program in the cartridge memory. A third launch
  fetched the cartridge afresh. The test ended with editor undo and a
  Sundiver round trip in 1,029 HDMI scans and 823,200 stereo pairs.
* Prepared alternatives offline while EDFB was available to the owner.
  The earlier integer reject and table enables fit in 6791. Adding
  the 256-entry cache took the initial mapping to 17,042 LUT4s and
  exhausted placement attempts on a desktop register. Synthesizing
  without wide LUT multiplexers brought it back to 15,866 LUT4s. The
  placement of 5587 kept the two overlay blocks at X25Y9 and X19Y9
  and needed no additional block RAM. It reached an estimated
  95.84 MHz on the 74.25 MHz pixel path and 52.62 MHz for 27 MHz.
  The transmitter and divider path checks passed.
* In 5587 the first eleven frames reused 395,980 texture words versus
  315,056 on EDFB, reducing external texture reads from 345,523 to
  264,599. This deliberately counts both the painter's immediate word
  and the larger read cache. Checked the second launch, undo and exit
  through the menu and F12 over 620 HDMI scans and 496,000 audio pairs.
  With 69BE the test receiver also verified the three possible forwarded
  clock patterns and return to the default pattern over 630 HDMI scans.
  Neither the additional cache nor the clock test has been assessed
  on the TV at this point.
* Rebuilt EDFB and 5587 from clean build directories. For each one
  the inputs, synthesized netlist, routed design, timing report, board
  manifest and final bitstream compared byte for byte with its first
  build. The two bitstreams have SHA-256 prefixes 8e698fa0 and 38ce327b.
* In the full EDFB system model, 603 game frames matched after HDMI
  decoding. F12 resumed the compiled desktop and undo worked after
  2,019 scans, 1,615,200 stereo pairs and 21 SPI transactions. The
  simulated cartridge with one flipped bit failed its CRC check and
  returned safely to the edited desktop. A separate run saved the
  changed document after returning. The storage monitor checked five
  sector erases, 65 page programs and CRC CD28E23C. This matched
  the 5587 simulation. No hardware replay or real document save was
  required for these tests.
* The owner reported steady picture and sound on HDMI 2 and a working
  F12 on EDFB. Chose that exact configuration for startup and received
  permission to replace 55D9. The alternate builds remain offline
  experiments. A faster isolated result does not establish that a
  particular placement can sustain a signal on this TV.
* On the nine-map renderer run 6791 matched all 638,668,800 pixels in
  7,774,879,779 clocks with 316,416,872 reads. 5587 matched them in
  7,509,595,193 clocks with 220,993,476 reads. The first 603 game
  pictures on the second full computer model passed over 1,957 HDMI
  scans, including 1,565,600 stereo pairs, the return and undo.
* At installation time the Tang was in a game again. Closed just the
  input window. Checked that there was no checkpoint to overwrite and
  paused. Two independent reads of all 4,096 work words matched.
  Recovered this game on a private local copy of the simulator.
  Checked position, angle, skill, health, ammunition and kills before
  resuming and returning to Beacon. Sent F12 on the physical board.
  Verified a clean editor, all four documents and the original small
  text preference against the pre-upgrade backup.
* Backed up the full chip before changing the boot area. The two reads
  used different transaction sizes. Both and the saved disk image
  matched. Compared the original boot window, 55D9 system, files and
  settings, the two staged volumes and the remaining 720 KiB with the
  expected contents. Replaced 222 startup sectors in reverse order.
  The complete 8,388,608-byte comparison passed. The Tang restarted
  from flash with DONE, USERCODE EDFB, a mounted disc, the normal font
  and no startup errors. The control window remained closed.
* On a real cold start the owner saw the lighthouse, D16 beside
  Calculator and Flash before any PC launcher was open. Then read back
  USERCODE EDFB with the expected desktop signature FFE2099A. All four
  saved documents and the display preferences matched the verified
  pre-installation image. The normal input launcher accepted a neutral
  report and its keyboard and mouse window opened. The gate-level
  hand-off test independently ran 1,485,125 instructions through 5,175
  NANDs, including a click, menu exit, F4, F12 and editor undo.
* The owner then clicked D16 from the cold-booted desktop and confirmed
  movement, fire, steady picture and sound, F12 and the desktop pointer.
  Read the board status after the return. The disc was mounted, with
  448 input reports accepted, none rejected and no hardware errors.
  Left EDFB running with the same input-only window open. No further
  physical tests are needed for this installation.

### 29 December 2026 · Full episode in the hardware simulator

* Replayed all 11,088 inputs across nine maps in the full Verilog
  simulations of EDFB and the experimental 5587 cache design. Both
  matched the reference checksums for every game frame and every
  corresponding 720p picture decoded from HDMI.
* EDFB completed the test in 30,268 HDMI scans and 5587 in 28,725.
  Both returned to Beacon with F12, preserved the pending edit and
  compiled program, and passed the undo and Sundiver checks. EDFB
  remains the version tested on the TV and installed on the Tang.
