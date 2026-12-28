# Beacon on the Tang's own flash

**55D9 starts at the lighthouse desktop on HDMI.** Give the Tang power
and let the memory check and disc transfer finish. No PC program, SD card
or network connection is needed for startup. The word **Flash** in the
lower right identifies the local disc. There is no PC clock in this mode.

The [D16 upgrade](dock.md) puts the extended desktop and the cartridge
after the last pair of file records. Both desktops use the same files
and preferences. If your dock already includes D16, skip installation.

## Use it

1. For a new installation, read the [startup guide](startup.md), then use
   **Flash Standalone Beacon.cmd** once. Skip installation if the board
   already starts this way.
2. USB power alone is enough for startup. For PC controls, use a USB
   data cable to the PC, run **Keyboard and Mouse.cmd** and keep the
   input window focused. Press **F11** before changing TV inputs.
   Closing the window leaves Beacon running. Unplugging the cable
   cuts power, so save your work before moving it.
3. Click **Sum.gl** and press **F5**. Forge runs on the G16 and should
   report **02026**. Return to **Edit**, change the expression and press
   **Ctrl+S**. Wait for **Saved to Disc** before removing power. Give a
   Control setting about three seconds to settle before switching off.
4. The same documents and preferences return at the next startup. The
   desktop opens the first file. Select your saved file to continue.
   Unsaved text, undo history, open programs and window positions live in RAM.

The example disc starts with Flight.gl, Sum.gl, drift.gl and Notes.txt.
There are eight slots, each with up to 8,159 characters and 512 lines.
The Glimmer editor and Forge use the same [file rules](desktop.md#where-files-go)
on both desktop builds.

## Get a copy on the PC

With the standalone desktop running, use **Copy Tang Files.cmd**. It
reads the saved files and preferences twice. A matching snapshot goes
into a new subfolder under **Recovered Files**. This works while the
input-only window is open. **Save Editor Copy.cmd** can rescue a live
unsaved draft before powering down. Keep a separate backup of important
work.

To work with the exported folder, save your work, close the controls and
drop the folder onto **Beacon Desktop.cmd**. That starts the USB desktop
in temporary SRAM. Its changes stay in the PC folder. Power cycling brings
back the installed image. The two discs never synchronise automatically.

A full flash backup includes the local files as of the time it was made.
Keep its `startup.bin` and `startup.json` together. Both commands below
are offline. The first inspects committed records. The second exports
the last good documents and preferences, including unchanged examples,
into a new PC directory.

```powershell
python -m tools.station --inspect "path\to\startup.bin"
python -m tools.station --recover "path\to\startup.bin"
```

File recovery checks the backup's SHA-256 and the system disc CRC. It
can read a backup taken after an interrupted boot update even if the
configuration in that backup cannot start the board.

**Restore Startup.cmd** changes the FPGA boot stream only. Restoring a
650B or D863 backup keeps the local disc on the chip. A system disc CRC
error at startup stops the loader. Keep a backup, use **Beacon Desktop.cmd**
to run the USB build in SRAM, and inspect the failed disc before attempting
repairs. The installer refuses to erase an occupied system disc.

## Flash map

Addresses are byte offsets in the 8 MiB SPI NOR. These are separate from
the [SDRAM word addresses](architecture.md) used by the G16.

| Inclusive range | Purpose | Writer |
| --- | --- | --- |
| `000000–0DD899` | FPGA configuration and boot program | One-time installer |
| `100000–15FFFF` | 384 KiB system disc, including four examples | Installer, blank pages only |
| `160000–160FFF` | Format marker and CRC in the first eight bytes | Installer, last page written |
| `200000–20FFFF` | Two copies of preferences | Local controller |
| `210000–28FFFF` | Two copies per document in eight 64 KiB slots | Local controller |

The configuration is 907,418 bytes. It occupies 222 sectors including
1,894 preserved bytes in its last sector. The gaps and everything from
`290000` to `7FFFFF` are untouched. The installer reads the full chip
twice, backs it up, rejects incompatible data in the new ranges, and
checks every byte after preparing the disc and again after changing the
boot image. Installing the same image again skips unchanged writes.

## How it starts

The [boot program](../firmware/station.gl) and [disc controller](../rtl/station.v)
share the 27 MHz oscillator. Once configuration is complete, the FPGA
uses pins 59, 60, 61 and 62 for SCK, CS#, MOSI and MISO. The build sets
`--mspi_as_gpio` and leaves JTAG available. See the [board pin assignments](https://github.com/litex-hub/litex-boards/blob/master/litex_boards/platforms/sipeed_tang_nano_20k.py#L24-L30)
and [Apicula packer options](https://github.com/YosysHQ/apicula/blob/master/apycula/gowin_pack.py).

After the 8 MiB RAM test, the controller checks the flash ID and streams
98,304 doublewords at 6.75 MHz. Each 32-bit word is sent most significant
bit first and holds the lower G16 address in its low half. The format
marker is `42324401`. CRC-32/MPEG-2 covers all 393,216 payload bytes in
wire order. The controller will only signal a mounted disc after the
marker, CRC and file overlays have passed. The G16 then swaps from the
loader to the normal desktop. The hardware directly reads the same
program, compiler, cartridge and artwork as the USB build.

Each slot has two 32 KiB halves. Offset zero in each half contains a
16-byte commit record. For files, offsets `1000–4FFF` hold 16 KiB of G16
words, with padding cleared after the text terminator. The record contains
`42434610 + slot`, the complemented and ordinary 16-bit generation, a CRC
and its complement. Preferences use the value field directly. The newest
valid generation wins, with wraparound. The controller checks the file
before copying it over the example and checks it again during the copy.

A save targets the inactive half. The controller erases that half's old
commit sector first, then the four data sectors for a document. It
checks the write enable latch, polls completion and reads back the data
before committing the new header and checking it. This leaves the old
copy available if a write fails. A lost first save leaves the original
example or empty slot. Flash can still fail and the whole-board
configuration update itself is not atomic. The implementation uses the
[XT25F64F read, page program and sector erase commands](https://atta.szlcsc.com/upload/public/pdf/source/20221018/C80C47EF5B7D0232D25ECF8A64C2DCCD.pdf#page=29).
