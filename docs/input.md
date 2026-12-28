# Use the PC keyboard and mouse on the TV

**Keep your keyboard and mouse connected to the PC.** The same USB data
cable that powers and programs the Tang carries both controls. Windows
already handles your wired or wireless devices. The Tang renders its own
mouse pointer, menus and application windows on HDMI.

## Beacon 2 desktop

Power up the Tang and run only **Keyboard and Mouse.cmd** with any
[installed Beacon desktop](startup.md).

* **EDFB** boots directly to Beacon. **D16 beside Calculator** means the [cartridge is resident](dock.md).
  The same pad passes keyboard and mouse events to both programs.
  Click D16 or press **F4**. When the game appears the mouse turns
  your view. **Esc** releases it and **F1** captures it again.
  **F12** or **F8** returns to Beacon and restores the desktop pointer.
  You can also use **P**, **Up**, **Enter**, or hold both Tang buttons
  together for just over a second in the game. If you close the window
  during a game, reopen it, focus it and press **F11** to reconnect.
* **55D9** opens the lighthouse desktop by itself. The input window
  says **Tang flash · Input only**. There is no PC folder, clock service
  or background file traffic. **Ctrl+S** saves on the board.
* **650B** shows **Waiting for the PC system disc**. The launcher
  supplies the desktop from the PC or reconnects to a running session.
  **Ctrl+S** saves in the folder named in the input window.

**Beacon Desktop.cmd** starts a fresh USB session in temporary SRAM,
including when the Tang boots into standalone Beacon or Sundiver.

Leave the input window focused and press **F11** before switching to the
TV input. Press **F2** for large editor text. To work on a PC project,
drop a folder onto **Beacon Desktop.cmd**. Drop the same folder onto
**Keyboard and Mouse.cmd** when reconnecting. See the
[desktop guide](desktop.md) for editing, building and saving.

## D16

If you see **D16** beside Calculator, launch it directly from Beacon
using the instructions above. For a standalone game without Beacon,
start [the temporary cartridge](d16.md) with **D16 on Tang.cmd**.
If you close the controls, **Keyboard and Mouse.cmd** recognises D16
and reconnects to the running game. Use a single input window. **F11**
captures the mouse in full screen and **Esc** releases it. Press **P** to
pause the game before switching away.

## If Windows cannot find the Tang

Run **Check Tang USB.cmd**. It lists availability through the FTDI driver
without opening the channels, resetting the FPGA or writing to flash.
If the controls already have the board open, a busy result is expected.

* **Both available.** At the Beacon prompt or lighthouse, open **Keyboard
  and Mouse.cmd**. If you have just powered up into Sundiver,
  open **Beacon Desktop.cmd** for a fresh desktop.
* **In use.** Look for the existing Beacon window first. To load another
  image, save your work and close the input window, FPGA Controller and
  any serial terminal or programmer using the Tang.
* **Not detected.** Check Device Manager under Universal Serial Bus
  controllers. The USB check can flag a current Code 43 on a port
  previously used by an FTDI adapter. This is a clue because Windows
  may be unable to identify the device. If Windows shows **Unknown USB
  Device (Device Descriptor Request Failed)** or **Code 43** for the Tang,
  unplug USB at the PC,
  wait ten seconds and try another port directly on the PC. Try a known
  USB data cable if it still fails. Run the check again.
  [Microsoft USB troubleshooting](https://support.microsoft.com/en-us/windows/hardware/input-devices/mouse-and-keyboard-problems-in-windows)
* **Several boards.** Connect one Tang or use the command line with
  `--serial` and the debugger serial number without its A or B suffix.

**Unplugging USB power loses unsaved work in RAM.** If you can still
connect, save first. The USB check itself leaves the running session
alone. Both launchers wait up to three seconds for the two channels
on the same board. **Keyboard and Mouse.cmd** also waits up to ten seconds
for the FPGA to finish starting from flash before checking the receiver. If a
channel is missing, the launcher also checks the port using the read-only
[Windows device list](https://learn.microsoft.com/en-us/powershell/module/pnpdevice/get-pnpdevice).
This can take up to six more seconds.

## Sundiver, Beacon 1.1 and Workshop

1. Start the Tang with **D863** or **BDD7**. If you installed the [TV
   startup image](startup.md), just power it on.
2. On Windows, close FPGA Controller and any serial terminal. Double-click
   **Keyboard and Mouse.cmd**. The bridge uses Python 3.11+ with Tk and
   the stock D2XX driver. No extra Python packages are needed.
3. Click inside the pad if it says **Input paused**. When one TV serves as
   both displays, press **F11** to fill the PC screen before switching
   the TV to the Tang's input. Leave the pad focused.
4. Look at the TV. Right-click or press **Esc** to open Beacon. Move over
   **Orbit BASIC** and left-click. Type `RUN` and press **Enter**. Enter
   stops the example. Right-click to return to Beacon.
5. To return control to the PC, switch to another window or close the
   bridge. **F11** leaves full screen. Close the bridge before programming.

| Where | Mouse | Keyboard |
| --- | --- | --- |
| Title | Click the bottom Beacon strip for the desk. Click above it to launch. | Esc for Beacon, Space to launch |
| Beacon | Point and click an app. Wheel changes selection. | Arrows to select, Space to open |
| Sundiver | Hold left to steer toward the pointer and fire. Click the wheel for Nova. | Left and Right or A and D, Space or Z to fire, X for Nova, P to pause |
| RAM monitor | Click either side or turn the wheel to page. Click the footer to exit. | Left and Right change the address by eight words, Esc returns |
| Orbit BASIC | Click Run, Stop, Prev, Next or the input strip. The wheel pages the listing. | Type a line, Enter submits, Backspace corrects, Esc returns |

Moving the pointer highlights an app. Leaving it parked lets the keyboard
change the selection. The two physical buttons still work. The browser
simulator supports the same pointer controls directly on its picture.
The **Probe a pixel** tool takes priority while selecting a pixel.

![Beacon with Orbit BASIC selected](images/pointer.png)

## Try a calculation

In a fresh Orbit session, type each line and press Enter. `NEW` clears
the current BASIC listing. Click **Run** and look for **02026**.

```basic
NEW
10 LET A=1000
20 PRINT A*2+26
30 END
```

![The G16 displaying the result 02026](images/calculation.png)

The same test works over the real UART and in the simulator. Read the
[Orbit manual](orbit.md) for drawing and [play guide](play.md) for
the two-button controls.

## What the PC sends

The [onboard debugger](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html)
has two channels. The [Windows bridge](../tools/desk.py) checks the
Genesis signature on JTAG A and confirms a neutral report has reached
the FPGA over UART B. For Beacon 1.1 and standalone Beacon it releases A
after that handshake. Only USB Beacon keeps A open for the mounted
folder and clock. All normal
input travels one way over B at **115200 baud, 8 data bits, no parity,
one stop bit, no flow control**. The PC sends no video.

Only events in the focused window are forwarded. There are no global
hooks. Beacon 1.1 leaves Ctrl and Alt shortcuts on the PC. Beacon 2
forwards recognised editing shortcuts such as Ctrl+S. The bridge sends a neutral
report and drops pending local text when focus leaves. A 300 ms watchdog
releases held controls if reports stop. For connection problems, close
both controller windows, confirm USB data is available and run
`python -m tools.desk --check` for a neutral handshake. A receiver from
an older release will fail that check.

### Input report version 1

The [receiver](../rtl/serial.v) reuses the original UART. The envelope
uses [SLIP byte escaping](https://www.rfc-editor.org/rfc/rfc1055.html).
The seven-byte payload is specific to Beacon. Numbers below are hex.

| Offset | Field |
| --- | --- |
| 0 | `47` report type |
| 1 | Common controls. `01` left, `02` right, `04` fire, `08` Nova, `10` pause, `20` Beacon, `80` left click. Keep `40` clear. |
| 2 | Game controls. Bits 0–5 follow the common mask, ignored while Orbit requests text. |
| 3 | One character event, `00` for none, `08` Backspace, `0D` Enter or `20`–`5F` for printable characters. Uppercase letters before sending. |
| 4–5 | Little-endian `1 + y × 320 + x`. Coordinates run from (0,0) to (319,179). Zero means no pointer. A left click needs a position. |
| 6 | CRC-8 of bytes 0–5. Polynomial `07`, initial value zero, MSB first, no reflection or final XOR. |

Escape `C0` as `DB DC` and `DB` as `DB DD`, including the CRC. Put
`C0` at each end. The following complete reports release everything,
press the left button at (160,90), and type A respectively.

```text
C0 47 00 00 00 00 00 A9 C0
C0 47 80 00 00 21 71 D5 C0
C0 47 00 00 41 00 00 44 C0
```

Send a complete state on changes and refresh held state about every
70 ms. Clear the character field on repeats unless another character
is intended. The sender holds short taps for at least 24 ms and emits
wheel detents as separated left or right pulses. The FPGA keeps up to
16 characters and delivers one per display swap while OUT bit 8 is set.
A full queue drops the incoming character and counts the overflow.
The packet checksum detects transmission errors. Use a trusted local sender.

The G16 sees the low position byte in KEYS bits 8–15 and the high byte in
INPUT bits 8–15, sampled on the same swap. INPUT bit 7 toggles with each
character. Firmware masks off the position when decoding text. Read the
[port reference](architecture.md#input-and-debug-port) to inspect this.

### Input report version 2

The bridge checks the input version on channel A before sending a
report. USB Beacon uses `4702 534C` at the end of probe reply `5004`.
Standalone Beacon returns `4703 534C`. Its launcher verifies the disc
and a neutral UART report, closes channel A and retains just UART B.
Both keep the SLIP envelope and CRC from version 1. Six bytes precede
the CRC. Here `x` and `y` are absolute positions in the 1280 × 720 raster.

| Byte | Meaning |
| --- | --- |
| 0 | `0x60 \| (y >> 5)` |
| 1 | Common buttons, including wheel pulses, middle, right and left |
| 2 | Cartridge-only buttons for movement, launch, Nova and pause |
| 3 | Seven-bit text or special code with Shift in the high bit |
| 4 | Low eight bits of x |
| 5 | Low five bits of y shifted left three, plus the high three bits of x |
| 6 | CRC-8 |

The sentinel pair (2047, 1023) hides the pointer. A left press requires
a valid position. Arrow keys reach the editor as movement codes and
the game as game-only bits. Ordinary printable ASCII keeps its case.
Orbit maps its own character subset back to capitals. The bridge and
[receiver](../rtl/beacon_io.v) preserve short press and release edges
with their coordinates. The receiver queues eight button changes and
64 characters. Character 31 is an out-of-band application stop. A
switch clears pending input. The [desktop supervisor](../desktop/shell.gl)
reads a stable input snapshot between page swaps.

On 650B, the [PC disc service](../tools/beacon.py) has its own worker so that
verifying a file on channel A cannot hold a mouse release on channel B.
An idle bridge queries the disc every 750 ms and supplies local hours
and minutes. A pending save or preference change gets a second check
after 40 ms. Keyboard and pointer reports continue independently.
After three seconds without a heartbeat the clock disappears and
USB Beacon marks its disc offline. Standalone Beacon keeps its disc
available even when no input window is open.
The [volume](../tools/volume.py) accepts only simple ASCII text files
inside the chosen directory.

## With the PC off

Standalone Beacon boots to the desktop from USB power alone. The TV
game image D863 plays from its buttons. A wireless keyboard and mouse
still need a host. The next experiment is a
small Bluetooth-capable Linux board with a USB host port. Pair the two
devices there, use its existing [input subsystem](https://www.kernel.org/doc/html/latest/input/input.html)
and translate key, motion, button and wheel [events](https://www.kernel.org/doc/html/latest/input/event-codes.html)
into the reports above. Accumulate relative motion into a bounded
1280 × 720 position for Beacon 2 or 320 × 180 for the TV game image.
Confirm that the host can power the Tang and drive UART B before
choosing that hardware. This route keeps the current FPGA image and USB
cable and needs no video capture.

A microcontroller with a tested Bluetooth HID **host** stack for both
peripherals is another option. That route would need a separately assigned
3.3 V receive pin and a new hardware build. The current RX pin is driven
by the onboard debugger. Do not connect a second transmitter to it.
Neither standalone path has been hardware-tested.
