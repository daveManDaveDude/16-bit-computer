# D16 in the Beacon dock

![Beacon desktop with D16 next to Calculator and Flash at the right](images/resident.png)

## Play

Power the Tang and select its HDMI input. The lighthouse and the **D16**
tile appear without a PC program. Open **Keyboard and Mouse.cmd**, focus
the window and press **F11** before switching to HDMI 2. Leave the window
open for both applications.

* **F2** in Beacon switches between the two editor text sizes. The
  Tang automatically saves that preference after two seconds. It is
  shared with the standalone desktop.
* **Click D16** beside Calculator or press **F4**. The progress bar shows
  the first flash read. It takes about six seconds. Launching again is
  much quicker while the cartridge is still in RAM.
* **WASD** moves. Turn with the mouse or arrow keys, fire with left click,
  use doors with right click or **E**. **Shift** runs. **Tab** shows the
  map. **F7** toggles game sound. The Tang buttons also fire and use.
* **P** opens the menu. To leave via the menu, press **Up** from Resume
  to select **Back to Beacon**, then **Enter**. **F12** returns directly.
  The desktop pointer becomes active again in the same window. **F8**
  is a second return key if another PC program reserves F12.
  From the game, holding both Tang buttons together for just over a
  second also returns to Beacon without using USB.
* **F6** saves a checkpoint in RAM and **F9** loads it during this game.
  Leaving D16 discards the checkpoint. Each launch starts a new game.
  **Esc** releases the PC mouse. Click the pad or press **F1** to recapture it.
* Close and reopen **Keyboard and Mouse.cmd** to reconnect to a live game.
  Pause first. Removing USB power ends the entire session.

Beacon suspends the desktop while D16 owns the G16. Your editor buffer,
undo history, windows and last compiled program survive the trip. Save
files with **Ctrl+S** before removing power. **Copy Tang Files.cmd**
exports the local documents to a new PC folder. The original 55D9 and
the combined system share the same file slots and preferences.

### If the picture or controls disappear

* Keep power connected. A first launch takes about six seconds. A
  return key pressed during the progress bar takes effect once loading
  finishes.
* Leave **Keyboard and Mouse.cmd** focused and try **F8**. If **P**
  brings up the menu, choose **Back to Beacon**. The game ends on
  return, including its RAM checkpoint. Unsaved desktop work stays open.
* If the pad lost focus, select its window on the PC. Its heading says
  **Beacon** or **D16** according to the Tang's own report. To reconnect,
  close just the pad and open **Keyboard and Mouse.cmd** again. Use
  **F11** before switching the TV back to HDMI 2.
* If the TV loses the whole signal but the pad still says **D16**, try
  returning to Beacon before restarting anything. See the signal tests
  below. Power cycling loses unsaved work and ends a temporary SRAM test.

## Try the combined simulator

Drop your local WAD on **Resident D16.cmd** and choose option 5. This
opens **build/dock/Beacon-D16.html** with its own browser disc. It
runs the same desktop and game programs on one simulated G16 with 8 MiB
of RAM. It has no USB connection. Click inside the game to capture the
mouse, **Esc** to release and **F8** to return if the browser reserves
**F12**. The simulator skips the wait for a physical SPI transfer.
Keep this generated page private because it contains your game data.

## Install once from 55D9

Skip this section if the D16 tile is already present. The game data is
private. Use the full extracted Genesis16 release, Python 3.11 or newer,
the stock Windows D2XX driver and your own [shareware 1.9 file](d16.md).
The Tang must already have a working [55D9 local disc](flash-disc.md).
This upgrade checks the 8 MiB 0B4017 flash geometry and refuses occupied
target pages. Never unplug during a backup, write or verification.

1. Save documents and close all control windows. Drop your **DOOM1.WAD**
   on **Resident D16.cmd**. Option 1 previews sizes and hashes offline.
2. Use option 2 and type `STAGE D16` to back up the complete flash and
   write the additional volumes. HDMI goes dark for several minutes.
   The new configuration runs in **temporary SRAM**. Powering off at
   this point, after verification finishes, still starts 55D9 next time.
3. Open **Keyboard and Mouse.cmd**. Check the picture, play with sound,
   then use **F12**. Try a second launch and return through the menu.
   If power was removed after staging, option 3 loads SRAM again.
4. To keep the tested desktop, leave it running, save work and close the
   controls. Drop the same WAD on **Resident D16.cmd** and select option 4.
   Check the build ID and type the displayed `FLASH` confirmation. This
   takes a second full backup and updates the startup sectors. Wait for
   verification and automatic restart. Check a cold boot with no launchers.
5. For ordinary play use just **Keyboard and Mouse.cmd**. The WAD, build
   files, debugger and an open file service are unnecessary for play.
   Keep your installation files and private backups for recovery.

**Rollback.** Run **Restore Startup.cmd** and choose the verified
`startup.bin` from before installation. Keep the matching `startup.json`
beside it. This restores the boot area. The old disc, newer documents
and the two extra volumes remain on the chip. An interrupted stage may
be resumed with matching or blank pages. If a page differs, the installer
stops before writing. See [startup recovery](startup.md).

## Storage and execution

| Flash bytes, inclusive | Contents |
| --- | --- |
| `000000..0DDFFF` | 222 startup sectors, including the preserved final sector tail |
| `100000..160FFF` | Original standalone system and examples |
| `200000..28FFFF` | Existing paired records for preferences and eight files |
| `290000..2F0FFF` | Resident desktop, tools, Sundiver, artwork and defaults |
| `300000..74BFFF` | Packed D16 cartridge, 4,505,600 bytes on the tested build |
| `74C000..7FFFFF` | 720 KiB free at the end of the chip |

The loader borrows the SPI bus only after Beacon finishes saving. It
issues a single sequential READ at `300000`. A page has one presence
word and either zero or 1,024 data words. The FPGA chooses the addresses
and checks the signature, page tags and CRC-32/MPEG-2 before running code.
A bad image returns to Beacon. Only the ordinary Beacon file subsystem
can write to the document area.

The single G16 saves its 4,096 local words and borrows the program store
and nine graphics memories. The first MiB of the cartridge is moved to
SDRAM at `600000`, and its 256 KiB at `500000` moves to `740000`.
That protects the desktop and compiled image in the 8 MiB SDRAM.
D16 can only write its working banks and the two video pages. On exit
the supervisor reloads desktop graphics, code and local RAM. A warm
launch clears working banks 10 and 11. Compiling or reusing the shared
workspace can require another full load.

The renderer rebuilds the visible segment list every 40 columns. It
keeps the original order and lets the exact intersection test handle
objects near a boundary. The texture reader caches one aligned word
for the current column only. The CPU waits for that picture to finish
before changing any textures. These changes save memory traffic while
keeping the output at 1280 × 720. Each game pixel covers 4 × 4 TV pixels.

Two walls beside a corner can be less than one map unit apart.
Rounding both distances down before sorting could give a more distant
wall the first chance to fill the floor, leaving a thin vertical strip.
The resident renderer keeps 16 fractional bits for sorting. Texture
coordinates, projected heights and the G16 collision and weapon queries
retain their original integer formats. The 64-entry intersection list
uses distributed RAM so the resident design fits the Tang. When the
list is full the sorter compares a new hit against the last entry
before deciding whether to replace it.

While the G16 waits for a game frame the sixteen program memory blocks
can idle. The intersection unit tests which side of a ray each endpoint
lies on before feeding a new pair into the determinant multipliers.
The painter reads its shading and projection tables only when needed.

The pixel clock, raster and HDMI transmitter keep running through the
switch. One USB UART at 115200 baud sends the current input mode at
60 Hz. The foreground window sends absolute desktop reports or relative
D16 reports in response. The input launcher can select UART B even
when the programming interface is busy. Channel A is for independent
diagnostics, setup and explicit document recovery. During play the PC sends no game data, video, audio or files.

## Verified installation

On the Tang Nano 20K, **EDFB** passed a full 8 MiB flash comparison
and a cold start with no loader. The desktop appeared with the local
disc mounted. All four saved files and the editor size matched the
backup. With the PC sending input only, the HDMI 2 test covered a click
on D16, movement, firing, sound, F12 and the desktop pointer after return.

## Reproduce the tests

Run in the project root. In a clean source checkout, run
`python -m dock.install` once to restore the public build tables from
the included release, or build them with `python -m tools.desktop`. The hardware build
uses the same FPGA tools as [Beacon and D16](testing.md). Supply your
own local WAD for the end-to-end test. Use the packaged bitstream or
run the hardware build with the desktop assets present.

```powershell
python -m unittest tests.test_dock tests.test_d16 tests.test_beacon tests.test_station
python -m dock.check --wsl Ubuntu-24.04 --twice
python -m dock.graphics --wsl Ubuntu-24.04
node dock/gates.js
node dock/episode.js
python -m dock.web
node dock/web_test.js
python -m tests.dock_check
python -m dock.check --wsl Ubuntu-24.04 --reuse --buttons
python -m dock.check --wsl Ubuntu-24.04 --reuse --fault
python -m dock.check --wsl Ubuntu-24.04 --reuse --rebuild
python -m dock.check --wsl Ubuntu-24.04 --reuse --save-test
python -m dock.rtl
python -m dock.install
```

`dock.check` uses independent NOR, SDRAM, HDMI and UART models. It
executes a real edit, build, two game launches, both exits, undo and
a Sundiver launch. The button test checks that a short press does not
quit and that a sustained press works without new UART reports. The NAND test compares both
hand-offs with independent instruction emulation. The fault run flips a bit in the SPI stream.
The rebuild run recompiles Sum.gl and tests a third launch using a fresh
flash read after Forge has reused cartridge RAM. The save run makes
one edit to Sum.gl on the simulated chip and checks the document's
write addresses, data, CRC and commit order after quitting D16.
The `episode.js` test follows all nine maps, including the secret exit,
then checks F12 and undo. The integer sort checks the previous Tang
recordings for 11,083 E863 frames and all 11,088 1A9F frames, including
five menu frames. A second comparison checks the corrected pictures
against the digest from an unrounded depth sort. For a longer Verilog
test, add `--route 603` to
`python -m dock.check --wsl Ubuntu-24.04` for a trip into level two.
Use `--route 11088` for the full episode. Each test compares the
indexed game frames and the full-colour pictures decoded from HDMI.

`dock.graphics` checks the visibility lists and ordered intersections
against the software model. For all 320 columns in the nine starting
views the software uses a single list, while the hardware uses eight
shorter lists. The test then compares all 57,600 colour indices in
each of 132 views across the nine maps. The last view checks column 276
beside the Hangar steps. For a test without private media, run
`python -m unittest tests.test_dock.ResidentTests.test_subunit_wall_order_and_integer_queries`.
It compares 270 synthetic intersections in JavaScript and Verilog.
The cases include coincident surfaces, a 65th hit competing for the last
slot in a full table and distances separated by 1/8192 of a unit. The graphics test reports memory reads and
clocks for the renderer in isolation. Add `--episode` for a pixel-by-pixel
comparison of all 11,088 rendered frames. It pipes the display lists and
reference images directly to the Verilog test to avoid a gigabyte of
intermediate files.
The browser test runs the generated page with a deterministic clock
and checks that F4 and F12 preserve the editor text size. The hidden Tk window tests
the same keys with Num Lock enabled.

The last command in the block previews setup offline. On a running resident board,
`python -m dock.board` reports status. With controls closed, the
optional `python -m dock.exercise --run` uses the generated vectors
and keyboard bridge to launch and exit twice, then checks the editor
and mounted files. It takes control of the live desktop. Save edits and
dismiss dialogs first. The equivalent input-window check is
`python -m tests.dock_check --run`. It exercises the actual Tk event
handlers without moving your Windows pointer.

For a moving picture test on a real Tang, generate the local reference
with `node dock/episode.js --screens` after generating the normal
vectors. Close the controls and save any open work in Beacon. Run
`python -m dock.replay --run`. This plays 603 input reports through
the normal keyboard port and returns with F12. It compares the game
picture at each swap and the completed 720p scan one swap later. If
Windows samples late, the test requires the matching picture and game
signatures in the last sample before the swap and the next picture in
the new sample. A missing game tick or unobserved picture fails the
test. The longer `--frames 11088` run covers all nine maps. During
either run the test needs exclusive use of the keyboard port. Reopen
**Keyboard and Mouse.cmd** when it finishes. These tests leave the
startup image unchanged.

Use `python -m dock.signal --quiet` on a stationary, silent screen to
compare HDMI sync, data islands, info frames and audio packet bytes
against six independently generated schedules. With fresh vectors from
`python -m dock.check --vectors`, launch D16 and leave the mouse and
buttons alone. Add `--opening` to the signal check to compare the
six animated opening pictures in the game and at full 1280 × 720.
For a longer run use `--opening --samples 8500` and leave the game
untouched until it finishes. The analyser samples the digital words before serialization. An HDMI cable or TV failure is
outside its scope. The analyser is optional. Normal input does not
open it.
