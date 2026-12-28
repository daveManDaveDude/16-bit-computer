# Beacon 2 on Genesis 16

![Beacon with its system disc, editor and lighthouse](images/desktop.png)

Beacon has a desktop in the style of an early home computer. The menu
bar belongs to the desktop, the icons along the bottom open applications
and the front window receives the keyboard. The G16 runs the window manager,
editor, compiler and game. On the Tang it also draws the display and makes
the HDMI sound. The standalone build uses a [local disc](flash-disc.md).
All builds can use the PC keyboard and mouse over the same USB cable.
On the [resident D16 build](dock.md), click D16 to the right of Calculator
or press **F4**. The first load takes about six seconds. Return with **F12**
or **P**, **Up**, **Enter**. The same window supplies input throughout.

## First five minutes

| Starting point | What to do |
| --- | --- |
| The Tang says **Waiting for the PC system disc** | Run **Keyboard and Mouse.cmd** once. The PC sends the desktop, Forge, Sundiver, artwork and your files. Leave the window open for controls and saving. |
| The lighthouse appears by itself and the dock says **Flash** | Run **Keyboard and Mouse.cmd** for input only. Ctrl+S saves on the Tang. |
| The USB desktop is already on HDMI | Run **Keyboard and Mouse.cmd**. This reconnects without resetting the session. |
| The Tang has just powered up into Sundiver | Close any other Tang tools. Run **Beacon Desktop.cmd** to start a fresh desktop in temporary SRAM. It opens the input window too. |
| You want to try it without the Tang | Extract the whole [release](https://github.com/daveManDaveDude/16-bit-computer/raw/refs/heads/main/release/Genesis16.zip). Open **build/Beacon.html** or **Try Beacon.cmd**. No server or FPGA driver is needed. |

The Windows launchers use Python 3.11 or newer with Tk and the board's
D2XX USB driver. The USB cable must carry data. Wait for the RAM check
and disc transfer. Keep the input window focused and press **F11** to
fill the PC screen before changing the TV input. A click inside the pad
gives it focus. Switch away or close the pad to stop sending input.
If neither launcher can see the board, run **Check Tang USB.cmd** and
follow the [USB troubleshooting guide](input.md#if-windows-cannot-find-the-tang).

1. Click **Sum.gl** on the left and press **F5**. Forge should display
   **02026** in decimal and **07EA** in hexadecimal.
2. Click **Edit**, change `1000` to `1500` and press **F5** again.
   The answer becomes **03026**. Builds use the current text, including
   edits that have not been saved.
3. Click **Edit** and use **Save as** to keep your version as `Mine.gl`.
   Wait for **Saved to Disc**. Click the original **Sum.gl** to reopen it.
4. Open **Flight.gl**, press **F5** and steer with the arrows. Press
   **F8** to return to the editor. Change `speed` and try again.
5. Open **Control**, pick a colour scheme and click **Test sound**.
   **F2** doubles the editor text. Click the square in the editor's title
   bar to use the full desk.

![Forge displaying the five-word program and its answer](images/desk-forge.png)

Save before powering down or starting another SRAM image. The desktop
session, running programs, unsaved text and undo history are volatile.
The launchers above leave the boot configuration alone. For a permanent
desktop, [choose a startup image](startup.md). **Flash Standalone Beacon.cmd**
installs 55D9 for local boot and storage. **Flash Beacon.cmd** installs
650B for a PC-backed desktop.

## Windows and accessories

* Drag a title bar to move a window. Drag the striped lower-right corner
  of the editor to resize it. Its square title button maximises and restores.
  The middle button on other windows sends them behind their neighbours.
* Click an icon to bring its window forward. Right-click anywhere for
  the application list. **Esc** dismisses a menu or dialogue, then hides
  the front window. Hiding the editor preserves its document.
* **Disc** lists the mounted files and their byte counts. Click a name
  once, or use Up, Down and Enter in the Disc window.
* **Forge** builds a Glimmer program and reports code size, local RAM
  and the last output value. An error identifies a file and line. **Edit**
  brings the editor forward. An error in the current buffer also moves
  its caret to the line.
* **Sundiver** runs the original cartridge. **Esc** in the game opens
  Beacon 1.1, including [Orbit BASIC](orbit.md). **F8** leaves the
  cartridge and restores the Beacon 2 session.
* **Control** offers Harbour, Lagoon and Copper, a plain background,
  a large pointer, larger editor text, mute and a test chime. **Reset**
  restores the standard display and sound settings. Preferences are saved
  per disc while the bridge is connected.
* **Memory** reads the local RAM or any of 64 SDRAM banks. **Calculator**
  displays unsigned 16-bit decimal and hexadecimal results. It evaluates
  operations in order. Try `44*46+2=`. Press **C** to clear it.
* **Guide** shows a quick reference. The status line at the bottom also
  explains actions, save problems and build results.

![The Lagoon colour scheme, Control panel and Forge](images/desk-control.png)

## Shortcuts

| Keys or gesture | Effect |
| --- | --- |
| F1, F2 | Open Guide, toggle double-size editor text |
| Ctrl+N, Ctrl+O | New document, bring Disc forward |
| Ctrl+S, File → Save as | Save, or choose another name |
| Ctrl+W, Esc | Hide a window, or dismiss the current menu or dialogue with Esc |
| Drag across text, Shift + movement keys | Select text |
| Ctrl+A, Ctrl+X, Ctrl+C, Ctrl+V | Select all, cut, copy, paste using the desktop's own clipboard |
| Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z | Undo or redo, with 16 edits kept per open document |
| Ctrl+F, F3, Shift+F3 | Find without case sensitivity, next match, previous match. Searches wrap. |
| Ctrl+G | Jump to a line number starting at 1 |
| Home, End, Page Up, Page Down | Move within a line or by a screenful |
| Wheel, scroll bar | Scroll the editor or page through Memory |
| Tab | Insert two spaces |
| F6, F5 | Compile, or compile and run |
| F8 or F12 | Stop a build or application and restore the desktop, even for a loop without `show()` |
| F11 | Toggle full screen in the PC pad or a supporting browser |
| Ctrl+Shift+S in the simulator | Export the editor buffer as a local file, including an unsaved draft |

Browsers reserve some shortcuts. Use the menus and editor buttons if a
shortcut acts on the browser. **F8** avoids opening developer tools on
browsers that reserve F12.

![Double-size text in the maximised editor](images/desk-large.png)

## Where files go

**On standalone Beacon**, the Tang stores the examples, saved files and
preferences in flash. Wait for **Saved to Disc** before powering off. A
Control change takes about three seconds to persist. **Copy Tang Files.cmd**
exports saved files and settings into a new folder under **Recovered Files**.
Opening or closing the input window leaves the disc connected.

**On USB Beacon**, the default disc is the **Beacon Files** folder beside
the launchers. An empty folder receives example files on first use. To
use another project at the startup prompt, drop its folder onto **Keyboard
and Mouse.cmd**. To reconnect, drop the same folder there again. Dropping
a folder onto **Beacon Desktop.cmd** always starts a new session. A
folder with the eight [desktop sources](../desktop/) can
be used as a disc. Use a working copy, open **main.gl** and press **F6**
to build the desktop on the G16.

The bridge mounts a snapshot. Add, remove or rename files on the PC between
sessions. A save checks that its original file has not changed on the PC
and writes via a temporary file. A conflict leaves the editor modified.
Use **Save as** with a fresh name if space permits. If the PC folder no
longer matches at reconnect, restore the matching files before reconnecting.
Changing focus pauses keys and pointer movement. Closing the input window
also disconnects the disc and clock. The running machine keeps its RAM.

**To rescue a draft before a reset**, keep the Tang powered, close
the PC input window and run **Save Editor Copy.cmd** from the matching
release. It reads the editor twice over USB and writes a new timestamped
text file in **Recovered Files**. This also works with the desktop
suspended behind an application. It leaves both the mounted files and
the editor's modified flag alone. Once power is lost, RAM cannot be
recovered this way.

**In the simulator**, files and preferences use browser storage. The
simulator and the Tang have separate discs. Drag one or more valid files
onto the picture to add copies and restart the simulated desktop. The
simulator refuses duplicate names and imports with unsaved work. For a
separate blank disc, append `#demo` or another short name to the address
of **Beacon.html**. Reopen that same address to use it again. Export
important text with **Ctrl+Shift+S**. Browser storage may be unavailable
in private browsing or disappear when browser data is cleared.

All three environments fit eight documents per disc. A file holds up to
8,159 printable ASCII characters, including line breaks, and up to 512
lines. A filename starts with 1–19 letters, digits, underscores or hyphens,
followed by `.gl` or `.txt`. Windows device names are reserved. Save as
adds `.gl` when you omit the extension. Pressing Save during the modified
document prompt keeps the current document open after saving. Choose the
next file again when you are ready.

## How much RAM is there?

The Tang Nano 20K has **8 MiB of SDR SDRAM** and a separate **8 MiB of
configuration flash**. Each is specified as 64 Mbits. The SDRAM has four
physical banks, each containing 524,288 words of 32 bits. On-chip block
RAM also stores live code, local data, both display pages and graphics
tables. [Sipeed board specifications](https://wiki.sipeed.com/hardware/en/tang/tang-nano-20k/nano-20k.html) · [Gowin GW2AR data sheet, section 2.2.1](https://cdn.gowinsemi.com.cn/DS226E.pdf#page=15)

| Area | Available to software |
| --- | --- |
| Fast local RAM | 4,096 × 16 bits, or 8 KiB, for each running program |
| Active program store | 16,384 × 16 bits, or 32 KiB, separate from local data |
| SDRAM | 64 logical banks of 65,536 × 16 bits for the supervisor, disc, editor, graphics and Forge |
| Application workspace | 16 of those banks, 2 MiB total, cleared before each compiled program starts |

One G16 runs at 27 MHz. An ordinary instruction takes three clocks, giving
a theoretical upper bound of nine million instructions a second. Memory
transactions and drawing operations can take longer. The windows share
one event loop. Launching a program suspends the desktop, and returning
restores it. This is a single foreground machine. The screen layout and
workflows take inspiration from Workbench and the Archimedes. Applications
are native G16 binaries.

**Memory** starts on local RAM. Left and Right change banks, **L** returns
to local memory and Up or Down moves eight words. Page Up and Page Down
move 64 words. Home and End jump to the first and last page. Enter up to
four hex digits and press Enter to highlight a word. The local range is
`0000–0FFF`. An SDRAM bank covers `0000–FFFF`.

![Memory viewing SDRAM bank zero](images/desk-memory.png)

### Try the last word of RAM

Open a new document and enter this program. The first three `out` calls
select application bank 15, address 65535 and the value to write. The
next two select the same address for reading.

```vb
proc main()
  out(0x7e0f)
  out(65535)
  out(4321)
  out(0x7e0f)
  out(65535)
  out(input())
end
```

Press **F5**. Forge reports **04321**. Open Memory, press **L**, then
**Left** and type `FFFF` followed by Enter. Bank `003F` at `FFFF` holds
`10E1`. A new compile can reuse that memory. See the [hardware
reference](architecture.md#beacon-2-memory-and-task-switching) for the
port protocol and [Glimmer](glimmer.md) for the language.
