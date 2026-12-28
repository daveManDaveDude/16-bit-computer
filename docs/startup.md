# Choose what starts on the Tang

The Tang loads one FPGA configuration from flash at power-up. The
four-digit hexadecimal codes identify the builds in this release. Each
is a 16-bit checksum that the FPGA reports as USERCODE. The installer
also checks the full bitstream against its SHA-256 manifest.

## Beacon with D16 in the dock · EDFB

The [resident upgrade](dock.md) adds D16 to an existing 55D9 local
desktop. Select it in the dock or press **F4**, then use **F12** to
return. The PC supplies the mouse and keyboard through the same window.
Use **Resident D16.cmd** for setup only. The installer keeps the 55D9
disc and your saved documents available for a boot-area rollback.

## Standalone Beacon 2 · 55D9

**The desktop opens as soon as the Tang finishes starting.** No PC loader
or file service is needed. Look for **Flash** in the lower right. Run
**Keyboard and Mouse.cmd** only when you want the PC controls. The Tang
stores the examples, your saved files and preferences on its own chip.
Use **Copy Tang Files.cmd** to export the saved documents to a fresh PC
folder. See the [local disc guide](flash-disc.md).

## USB Beacon 2 · 650B

**If you see “Waiting for the PC system disc”, run only Keyboard and
Mouse.cmd.** The Tang has already loaded 650B and checked its 8 MiB of
SDRAM. The PC sends the desktop, Forge compiler, Sundiver, artwork and
files over the same USB cable. The lighthouse appears when the system
disc is ready. Keep the window focused and press **F11** for full-screen
controls. Leave it open to save to the **Beacon Files** folder.

If you close the window, run it again to resume the powered session.
Save before unplugging. Documents and preferences live on the PC.
**Beacon Desktop.cmd** restarts the session in SRAM. You can use it to
try Beacon on a board that normally boots into the game.
See the [desktop guide](desktop.md) for folders and shortcuts.

## Sundiver with HDMI sound · D863

**If the title appears when you turn the board on, you are ready to play.**
Select the Tang's HDMI input, then tap either button. The title is quiet.
The launch and shots should come through the TV. A PC is optional for
button play as long as the board has power.

The TV image **D863** includes the CPU, Beacon 1.1, Orbit BASIC, Sundiver,
the artwork and the 720p60 HDMI transmitter. It starts stereo sound on
its own. Scores, game progress, typed BASIC lines and any Workshop
cartridge in RAM last only for the current session.

## Choose a launcher

Extract the whole release into a writable folder on Windows. The tools
use Python 3.11+ and the stock D2XX driver. Connect one Tang Nano 20K
by USB data cable. Close the keyboard window, FPGA Controller, serial
terminals and other programming tools first.

| I want to | Run | Effect on flash |
| --- | --- | --- |
| Open or resume the installed desktop | **Keyboard and Mouse.cmd** | Leaves the board configuration alone |
| Try a fresh desktop | **Beacon Desktop.cmd** | Keeps the current startup image |
| Try the game and TV speakers | **Load HDMI Sound.cmd** | Keeps the current startup image |
| Compile or change cartridges | **Load FPGA.cmd** | Keeps the current startup image |
| Copy the entire boot chip | **Back Up Flash.cmd** | Reads twice and restarts the board |
| Boot into the desktop without the PC | **Flash Standalone Beacon.cmd** | Installs 55D9 and its system disc after confirmation |
| Add D16 to a 55D9 desktop | **Resident D16.cmd** | Stages two new volumes and offers a separate startup installation |
| Start at the Beacon system disc prompt | **Flash Beacon.cmd** | Installs the desktop image after confirmation |
| Make the game start automatically | **Flash Startup.cmd** | Installs the TV image after confirmation |
| Go back to a saved image | **Restore Startup.cmd** | Replaces the startup stream after confirmation |

After trying a temporary SRAM build, cycle power to get your installed
image back. There is no reason to reflash on every run.

## Install once

1. Try **Beacon Desktop.cmd** for the desktop or **Load HDMI Sound.cmd**
   for the game. Check the display and controls. Save your work and
   close other Tang windows.
2. For the local desktop, run **Flash Standalone Beacon.cmd** and type
   `FLASH 55D9`. For the USB desktop, use **Flash Beacon.cmd** and
   `FLASH 650B`. For the game, use **Flash Startup.cmd** and `FLASH D863`.
   Use the code displayed by your copy. Press Enter to cancel. No board
   access occurs before confirmation.
3. **Keep power and USB connected.** The picture disappears and the
   running session ends. Allow several minutes for backup, programming,
   verification and restart. Keep the window open until the result appears.
4. Look for full verification and a matching DONE and USERCODE. On a
   second installation of an identical image, expect a message that all
   writes were skipped.
5. After success, remove and restore power without running a loader.
   For 55D9, look for the lighthouse and **Flash** before opening any PC
   tools. For 650B, look for the disc prompt. In either case, run
   **Keyboard and Mouse.cmd** to check the pointer. For Sundiver, confirm the title and
   game effects. This cold start tests a separate path from the automatic
   reload performed by the tool.

Every installation or restore first saves a fresh local `startup.bin` and
`startup.json` under `backups/tang-<UTC timestamp>/`. Keep both files
together and save a copy of the original pair somewhere safe before
replacing the project directory. They are excluded from Git and the
release archive. **Back Up Flash.cmd** creates the same pair on demand.
Type `BACKUP` to confirm the interruption. After a read the tool tries
to resume a matching local build from the beginning, or reloads flash.

## Restore or recover

Open **Restore Startup.cmd**, select the original `startup.bin`, and
type `RESTORE` followed by a space and the displayed image code. Use only
a trusted backup from this board. The companion JSON records the size,
device, flash ID, SHA-256 checksum and a fingerprint of the USB debugger.
The tool checks these before restoring. It accepts the supported raw
uncompressed startup format. Keep an older known-good pair if a later
backup was taken during recovery.

Restoring a boot configuration leaves the system disc and local files
in place. A backup of a standalone Tang contains copies of its data.
To [recover the files](flash-disc.md#get-a-copy-on-the-pc) separately,
use `python -m tools.station --recover "path\to\startup.bin"`.

If the tool stops, keep the messages and the original backup. A failure
after erasing begins can leave the board without a working startup image.
After the tool exits and power is stable, use **Load HDMI Sound.cmd** for
a temporary session, then restore a known-good pair. If all bytes verified
and only the startup check failed, inspect `python -m tools.tang` and try
a cold boot first. Check the selected TV input and listen after launching.
A timeout alone does not justify writing the chip again.

## Command line

```powershell
python -m tools.flash
python -m tools.flash --check "path\to\startup.bin"
python -m tools.flash --backup
python -m tools.flash --install station
python -m tools.flash --install beacon
python -m tools.flash --install tv
python -m tools.flash --install workshop
python -m tools.flash --restore
```

The first two commands are offline. The rest prompt before opening USB.
Use `--serial` with the debugger serial number without the channel suffix
to select one device. The optional Workshop image **BDD7** starts with
video only and supports [replaceable cartridges](forge.md).

For testing, `python -m tools.flash --prepare-station` stages just the
system disc on unused pages, verifies all 8 MiB and restarts the existing
configuration. It requires the typed phrase `PREPARE DISC`. To try the
standalone logic in SRAM after that step, use
`python -m tools.tang --sram build/station.fs`. The regular standalone
installer includes disc preparation and skips it when the disc matches.

## Boundaries and verification

The [installer](../tools/flash.py) uses the board's existing JTAG
interface to access the boot flash. It checks the FPGA ID, two JEDEC
reads of `0B4017`, the flash parameter table and status. Unsupported
geometry, busy or protected flash, or inconsistent reads stop a write.
No chip erase or automatic removal of protection is available.

* Before writing, two reads of 8 MiB use different chunk sizes. The
  backup is flushed to disk and checked again before any sector changes.
* The standalone installer uses a separate, page-only writer at
  `100000–160FFF` and checks the reserved [file banks](flash-disc.md#flash-map).
  It refuses incompatible occupied pages and never erases a system page.
  The configuration writer stays confined to the original boot area.
* The 907,418-byte configuration spans 222 sectors. Each changed 4 KiB
  sector is rechecked before erasing, then checked for erase and program
  success. Pages are 256 bytes. The first sector and sync page come last.
  Both operations preserve the remaining 1,894 bytes in the last sector.
* Full readback checks the new stream and every byte outside it. Reprogram
  loads the FPGA from flash. The tool waits for DONE and checks USERCODE.
  An interrupted update is recoverable with JTAG but is not atomic.
* The [offline tests](../tests/test_flash.py) feed the real USB command
  bytes into a simulated flash device. They cover cancellation, failure to
  save a backup, protection, range limits, damaged data and recovery.

Hardware references include the [Gowin programming guide, chapter 7](https://cdn.gowinsemi.com.cn/UG290E.pdf#page=98),
the [XT25F64F flash commands](https://atta.szlcsc.com/upload/public/pdf/source/20221018/C80C47EF5B7D0232D25ECF8A64C2DCCD.pdf#page=17)
and the [openFPGALoader Gowin backend](https://github.com/trabucayre/openFPGALoader/blob/v1.2.0/src/gowin.cpp#L971).
See the [play guide](play.md) and [keyboard and mouse guide](input.md)
for controls after startup.
