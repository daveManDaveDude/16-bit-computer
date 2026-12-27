# Sundiver sound

**Load HDMI Sound.cmd** configures the Tang Nano 20K in SRAM with stereo
effects. The title is quiet. Press a button to launch. The game makes the
sounds itself, so the PC controller can be closed. **Load FPGA.cmd** remains
available for a display that prefers the video-only DVI stream over HDMI.
Both run the same cartridge and support USB control and compilation.

In the browser, click the speaker or press **M** before launching. Effects
are initially muted. Retriggering the same effect restarts that voice.
Different effects overlap. A browser can resample the output to match its
audio device and its scheduling differs from the FPGA by up to a frame.
No music or recorded samples are required.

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

## Transmitter

The optional [audio transport](../rtl/av.v) takes the same Vesper pixels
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
| 1430–1437 | Data preamble |
| 1438–1439 | Leading guard |
| 1440–1471 | Audio, one or two consecutive stereo samples |
| 1472–1503 | Audio clock regeneration, AVI or Audio InfoFrame, otherwise null |
| 1504–1505 | Trailing guard |
| 1640–1647 | Video preamble if the next line is active |
| 1648–1649 | Video guard if the next line is active |

The clock packet repeats every 45 lines, or 1,000 times per second.
N = 6,144 and CTS = 74,250. The other two metadata packets occur at lines
720 and 721. The clock counter runs across video frames to preserve that
rate. Each packet carries one header and four subpackets with separate BCH
check bytes. Channel status and block starts repeat every 192 samples.

The wire format follows the [HDMI 1.3a specification, sections 5, 7 and 8](https://ez.analog.com/cfs-file/__key/telligent-evolution-components-attachments/00-317-00-00-00-05-21-37/HDMISpecification13a.pdf#page=59).
The [ALSA channel status definitions](https://www.alsa-project.org/alsa-doc/alsa-lib/asoundef_8h_source.html)
are a second reference for consumer PCM. The circuit and receiver in this
project are original implementations.

## Tests and diagnostics

Run `python -m unittest tests.test_audio -v`. The first test compares 35,000
stereo samples, including silence and overlapping retriggers. The second
runs three video frames using independent oscillator and pixel clocks. It
recovers RGB, checks control intervals and sends the raw island symbols to
a Python receiver. This checks all packet residues, metadata checksums, sync,
channel flags, stereo parity and 2,400 samples against the browser output.
It also tests rejection of a damaged subpacket.

On an idle board, `python -m tools.device_test --load-audio` replaces the
volatile configuration and runs the hardware replays. For read-only
diagnostics use `python -m tools.board`. The ports report contains
`hdmi_audio`, an eight-bit rolling `samples` counter, and `level`, a
short activity indicator that falls to zero in silence. Those taps are
upstream of the cable. Hearing the effects on a display remains the final
listening check.
