# Sundiver sound

**Run Load HDMI Sound.cmd to play Sundiver through the TV.** The current
package includes the 19F8 image for the Tang Nano 20K. It boots with
video only. The loader selects 720p60 with stereo 48 kHz PCM on the
next vertical blank and verifies the mode over USB. Tap either button
to launch. The title screen is quiet. The controller window can stay
closed. The owner confirmed game effects, a continuous picture and no
remaining whole-picture movement on HDMI 2 in this mode.

Use **Load FPGA.cmd** for the video-only A2E9 image and [Workshop](forge.md).
Both configurations use the same Glimmer program. 19F8 keeps the 128-bit
debug port and uses a fixed cartridge. A2E9 also has the 768-bit cartridge
interface and disk cache. The Windows loaders write temporary SRAM and
leave flash untouched. Run your chosen loader again after a power cycle.
Replace older ZIPs that contained the experimental 9C7E or 0D2E images.

In the browser, click the speaker or press **M** before launching. Effects
are initially muted. Retriggering the same effect restarts that voice.
Different effects overlap. A browser can resample the output to match its
audio device and its scheduling differs from the FPGA by up to a frame.
No music or recorded samples are required.

## PC sound while playing on the Tang

The optional PC output is useful with A2E9. Leave it muted when using TV
sound to avoid duplicate effects. Run **FPGA Controller.cmd** with the
board already showing the game. Use
the output menu to choose speakers or headphones connected to the PC.
**M** or **PC sound off** turns on the effects. Click **Test** to hear the
launch sound. You can still play with the two physical buttons. If the TV
is showing the Tang's HDMI input, the PC's own HDMI audio may be inaudible.
Choose a different output in the controller in that case.

Sound starts muted. It uses the selected Windows output for this program
only. The controller never changes the system volume or default device.
In Orbit BASIC, the M key types a letter. Use the on-screen sound button.
Mute, then enable sound again if a device has been disconnected.

The Windows controller polls the eight-bit event number and most recent
SFX code over USB. It synthesizes the same 48 kHz, signed stereo samples
and keeps a separate buffer per effect. Repeated events restart one voice.
When multiple SFX writes occur between polls only the last one is visible.
The timing depends on USB and the Windows mixer. The FPGA continues to run
the entire game if you close the controller. See the [controller source](../tools/pad_audio.py)
and the Windows [waveOut API](https://learn.microsoft.com/en-us/windows/win32/api/mmeapi/nf-mmeapi-waveoutopen).

## Inspect a sound

Choose **Machine → Audio → Inspect a voice**. Leave the selector on **Last**
to follow the game's most recent SFX command, or choose a particular effect.
Use **Listen** to play it once. Drag on the stereo waveform to select a sample.
For example, Nova at sample 8,145 gives left −936 and right −1,248. Follow
`wave`, `volume`, `product` or either output to the NAND gates behind it.

Switch the Logic circuit to **HDMI audio packet**. Choose a character from
0 to 31. The blue lane carries the header and the island start marker.
The green and red lanes carry adjacent bits of each subpacket. Try the last
four characters to inspect the sample check bits. These probes reconstruct
one isolated voice starting at channel-status index zero with both sync
signals low. The real transmitter mixes the active voices, advances the
channel index continuously and inserts a second packet only when needed.

## G16 interface

Use `sfx(1)` through `sfx(8)` in Glimmer. The corresponding instruction is
SFX, opcode 000F, with the effect number in A. Other values produce no sound.

| Code | Voice | Duration at 48 kHz |
| --- | --- | --- |
| 1 | Blaster | 85 ms |
| 2 | Shield hit | 85 ms |
| 3 | Explosion | 171 ms |
| 4 | Hull hit | 341 ms |
| 5 | Launch or new wave | 341 ms |
| 6 | Nova | 341 ms |
| 7 | Pickup | 171 ms |
| 8 | Game over | 683 ms |

[effects.v](../rtl/effects.v) transfers the event from 27 MHz by holding
its data and synchronizing a toggle. Even back-to-back SFX instructions
are more than eight pixel clocks apart. One bit per voice queues starts
until the next sample. Repeated writes to the same voice in this interval
coalesce. A 24-bit phase accumulator and signed pitch increment per slot
generate sweeps. Impacts add filtered deterministic noise. An eight-bit
attack and decay envelope scales each sample. One signed shift-and-add
multiplier and two accumulators service all eight slots in 89 clocks.
The maximum magnitude of their sum is 32,640. The [browser implementation](../web/effects.js)
independently constructs each voice with integer arithmetic.

## HDMI transmitter

The [audio transport](../rtl/av.v) takes the same Vesper pixels
as the video-only build. It delays the timing coordinates four clocks to
match the display pipeline. The existing TMDS encoders, 5× serializer clock
and differential pins serve both builds. Active video retains full-range
RGB and 1280 × 720 resolution. The signal is fixed for this display mode.
It has no EDID negotiation or content protection.

The raster has 45,000 lines per second. One sample per line plus a second
every fifteenth line gives 48,000 stereo samples per second. The two
synthesis requests use pixels 320 and 920, leaving ample time to finish.
The receiver reconstructs a uniform sample clock. Source sample values are
signed 16-bit PCM left-aligned in 24 bits per channel.

| Pixel clocks | Transmission |
| --- | --- |
| 1302–1309 | Data preamble |
| 1310–1311 | Leading guard |
| 1312–1343 | Audio, one or two consecutive stereo samples |
| 1344–1345 | Trailing guard on an audio-only line |
| 1344–1375 | Optional second packet for audio clock regeneration, AVI or Audio InfoFrame |
| 1376–1377 | Trailing guard if there was a second packet |
| 1390–1429 | Horizontal sync |
| 1640–1647 | Video preamble if the next line is active |
| 1648–1649 | Video guard if the next line is active |

Mode 8E places the complete data island before horizontal sync. The
leading and trailing edges of vertical sync coincide with the leading
edge of horizontal sync. The four serializers have a separate reset
shift register clocked on the falling edge of the pixel clock. The
clock divider is placed at X28Y54/CLKDIV_HCLK1_SECT0.

The clock packet repeats every 45 lines, or 1,000 times per second.
N = 6,144 and CTS = 74,250. The other two metadata packets occur at lines
720 and 721. The clock counter runs across video frames to preserve that
rate. Each packet carries one header and four subpackets with separate BCH
check bytes. Channel status and block starts repeat every 192 samples.

The wire format follows the [HDMI 1.3a specification, sections 5, 7 and 8](https://ez.analog.com/cfs-file/__key/telligent-evolution-components-attachments/00-317-00-00-00-05-21-37/HDMISpecification13a.pdf#page=75).
Channel 0 bit D3 goes low at pixel 1312 and high for the remaining 31 or
63 characters. A second packet continues the same island. See Figure 5-3
and the [HDMI compliance test for preambles and guard bands](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/388/1222.HDMI_2D00_CTS_2D00_1.4b.pdf#page=157).
The [ALSA channel status definitions](https://www.alsa-project.org/alsa-doc/alsa-lib/asoundef_8h_source.html)
are a second reference for consumer PCM. The circuit and receiver in this
project are original implementations.

## Tests and diagnostics

Run `python -m unittest tests.test_audio tests.test_hdmi -v`. The tests compare 35,000
mixed stereo samples, including silence and overlapping retriggers. The NAND
voice circuit checks all 106,496 sample updates across the eight effects.
The link test flips between two real game display lists over three frames
using independent oscillator and pixel clocks. It recovers RGB, checks control
intervals and sends the raw island symbols to a Python receiver. This checks
the 2,306 packets for BCH errors, metadata checksums, sync, markers,
channel flags and stereo parity. It compares 2,400 stereo samples with
the browser output. The NAND packet
circuit checks each of the 72,000 three-lane audio characters. Negative
tests corrupt a subpacket and three positions of the island start marker.

The [full replay](testing.md#digital-video-receiver) also recovers the
individual audio samples directly from the serializer inputs during the
desktop and flight recordings. Its reference uses each retired SFX
instruction and the browser's voice waveforms.

## Switching and checking the live board

Close FPGA Controller before using these commands. **The first command
replaces SRAM and resets the game.** The remaining commands work on a
running 19F8 without changing the cartridge, controls or game position.

| Command | Action |
| --- | --- |
| `python -m tools.board --load-audio` | Load 19F8 and enable normal game audio. This is what the Windows launcher runs. |
| `python -m tools.board` | Read CPU, video and ports. Look for `hdmi_audio`, `samples` and `level`. |
| `python -m tools.hdmi --silent` | Compare the six repeating blanking signatures on a silent title screen. |
| `python -m tools.hdmi --mode compact --demo` | Play a launch and two shots every 2.5 seconds for 45 seconds. The board then returns to video only. |
| `python -m tools.hdmi --mode compact --keep` | Restore normal game audio with no timer or test effects. |
| `python -m tools.hdmi --mode dvi` | Switch to video only until another request. |

Loading the bare .fs with a different programmer leaves 19F8 in video-only
mode. Use the Windows loader with D2XX or send AD8E over the [G16 debug
port](architecture.md#input-and-debug-port) to enable sound.

The monitor folds 277,500 groups of horizontal blanking symbols per
refresh into one 32-bit value. In silence the 192-sample status cycle and
45-line clock packet schedule repeat together every six refreshes. These
signatures can collide, and cannot establish what the TV actually received.
See the [engineering journal](journal.md) for the separate listening test.
