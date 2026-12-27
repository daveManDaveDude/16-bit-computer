# Flying Sundiver

## Start on a computer

Extract the archive first. Open **build/Genesis.html** in a desktop browser.
All program code, art, source and debugger panels are inside that file. There
is no installation, network connection or local server to set up. On Windows
you can also double-click **Play Sundiver.cmd**.

**Watch flight** below the fresh title screen starts a 53-second replay
from reset. The recorded switches light up as the pilot steers, fires and
uses Nova. At normal speed the first carrier appears after about 43 seconds.
Press a game key or choose **Take control** any time to fly from there.
The recording ends paused on wave four, with 4,350 points and two lives.
To practise the carrier fight, open **Rewind**, go back to frame 02760,
press **Run** and take over. Restart the computer to see the demo button
again. Restart clears game progress and the current recording.

## Start on the Tang Nano 20K

Connect the board by its USB-C data port and plug its video output into an
HDMI display. Select the matching input. If Sundiver is already running, the
board needs no PC program to play.

For automatic startup, [install the TV image once](startup.md). To try
it in temporary memory, run **Load HDMI Sound.cmd** from the current
extracted archive. Look for USERCODE **D863** and the HDMI
sound confirmation. The title is silent. Tap either button to launch
and listen for the engine and shots. The FPGA generates the audio, so
you can close the loader and play using the two buttons.

Use **Load FPGA.cmd** for video-only output and cartridge development
(**BDD7**). Both loaders use Python 3.11 or newer on Windows and the
stock FTDI D2XX driver.
The loader looks for a single compatible Tang USB debugger and checks the
GW2A(R)-18C device ID. It replaces the current volatile FPGA configuration.
It leaves flash and the USB drivers alone. Wait for DONE and USERCODE verification.
Keep USB power on. A new power cycle restores whatever was previously in flash.

**Keyboard and Mouse.cmd** forwards the PC keyboard and mouse while the
window has focus. Press **F11** to fill the PC screen. Right-click on
the pad for Beacon. Hold left in the game to steer and fire. Click the
wheel for Nova. The browser supports these controls directly on the
picture. See the [input guide](input.md) for the desktop and BASIC.

The separate **FPGA Controller.cmd** window sends keys and debugger
commands. Keep it focused while playing and look at the TV. Closing
the window releases the keys. The board times out missing input after
300 ms. Only one program can use the debugger at a time. Close the controller
before reloading or running hardware tests.

Leave PC sound off when listening through the TV to avoid an echo.
For [PC sound](audio.md) with the video-only build, choose speakers or headphones in the
controller window and click **PC sound off** to enable it. **Test** plays
the launch sound. The **M** shortcut toggles sound outside Orbit BASIC.
Physical button play works with this window open or closed. The controller
must stay open for PC sound.

The key panels also respond to the mouse. **F5** freezes and resumes the
processor, **F7** steps one instruction and **F8** steps to the next frame.
The instruction register, program counter and frame number update live.
The display continues refreshing while the computer is frozen.

If your board uses an openFPGALoader-compatible driver, the alternative
SRAM command from the extracted directory is
`openFPGALoader -b tangnano20k -m build/genesis.fs`. The included USB
controller and hardware tests use Windows D2XX specifically.

## Load your own program

Close both input windows. Run **Load FPGA.cmd** to enable Workshop. The
HDMI sound build uses a fixed ROM. Drop a .hex file from
Studio onto **Load Cartridge.cmd**. Double-clicking the command opens a
file picker. For a .gl program the Tang will compile the source first.
The PC provides disk space through USB. Keep the entry point and its
includes in a single folder with at most 31 Glimmer files. Try
**examples/drift.gl**, then use the two buttons to steer the ship.

This replaces temporary program memory and starts a fresh session. The
game and high score reset. To restore Sundiver, use **Load HDMI Sound.cmd**
for TV audio or `python -m tools.workshop --game` to stay in Workshop.
The [Forge guide](forge.md)
explains how to compile an entire cartridge and rebuild Forge on the Tang.

## Controls

| Action | Keyboard | Two small user buttons |
| --- | --- | --- |
| Launch or retry | Space | Tap either |
| Steer | Left and Right, or A and D | Hold the corresponding button |
| Fire | Hold Space or Z | Automatic once you play with the buttons |
| Spend full Flux | X or Shift | Tap both |
| Pause or resume game | P | Hold both about 1.1 seconds, then release |
| Open Beacon | Esc | Hold both about 2.5 seconds, then release |
| Choose an app or page RAM | Left / Right | Tap one |
| Open an app, return from guide or RAM | Space | Press both together and release |
| Run or stop Orbit BASIC | Type RUN and press Enter, then Enter to stop | Tap both |

With the two-button controls, longer holds pass through the shorter actions.
A long hold can use a full Flux meter. In Beacon choose **Resume flight**
to return to a suspended game. **Title screen** discards the flight.
The high score lasts until reset.

## The first three waves

Shoot gaps in the patrol and watch for ships that break formation. The
three shields intercept enemy fire while your shots pass through. A flashing
ship is briefly protected. Chain kills within a second and a half to build
the multiplier up to five. Each kill charges Flux. Shoot the courier and
catch its diamond to fill the meter in one go.

At full Flux, fire Nova for three seconds of protection and a spread of shots.
Every third wave brings a moving carrier with escorts. Watch its health bar,
avoid its three-shot volleys, and destroy all the escorts as well. Clearing
a carrier restores a life up to a maximum of five.

## Debugger keys

In the browser, **F** toggles full screen, **M** toggles effects and **?**
opens help. In the simulator and the FPGA Controller window, **F5** freezes
or runs the processor, **F7** or **F10** steps once and **F8** advances
to the next presented frame. Freezing the processor differs from the game
pause key. P leaves Beacon and the display running.

* Select a chip on **Machine** for live values. Select **Display → Probe a pixel**
  and click the picture. On **Logic** try Sprite fetch, Colour mixer or TMDS lane.
  H and V are physical pixel clocks and scan lines. Each logical pixel spans
  four of each. Adjacent identical inputs show **Steady**.
* **Machine → Audio → Inspect a voice** opens a stereo waveform. Choose an
  effect, click **Listen**, then drag over the plot to inspect a sample.
  Switch to **HDMI audio packet** to see the three encoded lanes.
* Pick a named bus and bit, click a gate to trace its inputs and use the back
  arrow to retrace the path. Drag the canvas or use the mouse wheel. Wire IDs
  are local to the selected circuit. Replay freezes execution and shows
  simultaneous transitions in units of one NAND delay. The diagram shows
  two or three levels of inputs at a time. Continue clicking to go deeper.
* **Timing** draws the two inputs and output of the selected NAND. Drag the
  graph to pin this capture. Click the A or B name to follow that wire.
  **Find pulse** visits temporary changes within a phase, widest first.
  The slider counts groups of simultaneous changes. The label at the top
  left of the graph shows elapsed NAND delays since the phase began.
  A manual pause instead shows the current instruction and its predecessor.
* In **Register latches**, choose an accumulator, index, PC or stack pointer
  for the sampled write. The other choices replay successive input values.
  Watch the master change on Load, then the output change on Transfer.
* **Memory** shows RAM, both stacks, both display lists and the ROMs. Jump
  to a hex word address or pick a named variable. **Trace stored bits** shows
  the last write to RAM or a stack slot. **Trace read bus** drives two
  test addresses through the decoder for RAM, program ROM or either stack.
  Use **Rendered RGB565** to pick
  a colour, then **Trace this pixel** to inspect its mixer inputs.
* **Source** pairs a Glimmer line with its generated assembly. Click a line
  number or instruction address to add or clear a breakpoint. Follow PC
  scrolls to the sampled instruction. Stop before stepping through a routine.
* **Rewind** pauses and opens two sliders. Choose a frame, then an instruction
  in it. **Latest** restores the original position. Running, stepping or
  advancing a frame from an earlier point discards its future. Reset clears
  the history. Follow the [ship tracing exercise](lab.md) for a walkthrough
  of **Find drawing instruction**, **Find last write** and **Call stack**.
* Use **Instruction engine** for normal play. It samples adjacent instructions
  each frame. **NAND engine** evaluates the CPU netlist for every instruction
  and the Vesper circuits for each displayed image. **Timed NAND** also follows
  each transition through the CPU and clocked storage. Try F7 first. F8 may
  take several seconds in this mode. Pause can interrupt a long frame.
