# Keep Sundiver on the Tang

**If the title appears when you turn the board on, you are ready to play.**
Select the Tang's HDMI input, then tap either button. The title is quiet.
The launch and shots should come through the TV. A PC is optional for
button play as long as the board has power.

The Tang loads its FPGA configuration from external flash at power-up.
The TV image **D863** includes the CPU, Beacon 1.1, Orbit BASIC, Sundiver,
the artwork and the 720p60 HDMI transmitter. It starts stereo sound on
its own. Scores, game progress, typed BASIC lines and any Workshop
cartridge in RAM last only for the current session.

## Beacon 2 is a temporary desktop

**Beacon Desktop.cmd** loads 650B into SRAM and mounts a folder over USB.
Saved files and preferences live on the PC. A power cycle returns to the
installed image. **Keyboard and Mouse.cmd** reconnects to a running session.
**Flash Startup.cmd** still installs D863. It does not install Beacon 2.
See the [desktop guide](desktop.md) for the distinction between working
RAM, PC files and startup storage.

## Choose a launcher

Extract the whole release into a writable folder on Windows. The tools
use Python 3.11+ and the stock D2XX driver. Connect one Tang Nano 20K
by USB data cable. Close the keyboard window, FPGA Controller, serial
terminals and other programming tools first.

| I want to | Run | Effect on flash |
| --- | --- | --- |
| Try the game and TV speakers | **Load HDMI Sound.cmd** | Keeps the current startup image |
| Compile or change cartridges | **Load FPGA.cmd** | Keeps the current startup image |
| Copy the entire boot chip | **Back Up Flash.cmd** | Reads twice and restarts the board |
| Make the game start automatically | **Flash Startup.cmd** | Installs the TV image after confirmation |
| Go back to a saved image | **Restore Startup.cmd** | Replaces the startup stream after confirmation |

The first two commands program temporary SRAM. After an experiment, cycle
power to get your installed image back. There is no reason to reflash on
every run.

## Install once

1. Try **Load HDMI Sound.cmd** first. Check that the screen stays steady
   and the game makes sound on your display.
2. Run **Flash Startup.cmd**. Type `FLASH D863` for this release, or
   press Enter to cancel. No board access occurs before confirmation.
   Here and in the restore tool, use the code displayed by your copy.
3. **Keep power and USB connected.** The picture disappears and the
   running session ends. Allow several minutes for backup, programming,
   verification and restart. Keep the window open until the result appears.
4. Look for full verification and a matching DONE and USERCODE. On a
   second installation of an identical image, expect a message that all
   writes were skipped.
5. After success, remove and restore power without running a loader.
   Confirm the title and game effects. This cold start is a separate
   check from the automatic reload performed by the tool.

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
python -m tools.flash --install tv
python -m tools.flash --install workshop
python -m tools.flash --restore
```

The first two commands are offline. The rest prompt before opening USB.
Use `--serial` with the debugger serial number without the channel suffix
to select one device. The optional Workshop image **BDD7** starts with
video only and supports [replaceable cartridges](forge.md).

## Boundaries and verification

The [installer](../tools/flash.py) uses the board's existing JTAG
interface to access the boot flash. It checks the FPGA ID, two JEDEC
reads of `0B4017`, the flash parameter table and status. Unsupported
geometry, busy or protected flash, or inconsistent reads stop a write.
No chip erase or automatic removal of protection is available.

* Before writing, two reads of 8 MiB use different chunk sizes. The
  backup is flushed to disk and checked again before any sector changes.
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
