# Handoff: office temperature and humidity monitor

Written 2026-12-26, at the end of the session that designed and built the first version. Updated the same day with the enclosure design.

## Where things stand

The app, SD card scripts and README are written, reviewed and committed on `main` (local repo, no remote). All 252 tests pass. **It has only run on the Mac with a simulated sensor, never on a Pi.** The owner has run the simulated version on the Mac and is happy with it. The owner then asked for a dew point graph (D16 to D19, H8), which is built and tested on the Mac. The SD card has not been prepared yet.

A 3D-printed enclosure is designed but not printed. It is waiting for the owner to measure the jumper wires (see [Enclosure](#enclosure)).

| Read | For |
|---|---|
| [README.md](README.md) | Installing, using, troubleshooting |
| [REQUIREMENTS.md](REQUIREMENTS.md) | What was agreed (approved) |
| [DESIGN.md](DESIGN.md) | How it works and why (approved) |
| [docs/screenshots](docs/screenshots) | The real app with simulated data |
| [docs/mockups](docs/mockups) | The approved mockups |
| [Office monitor dock](https://claude.ai/artifact/QZszhTjBQqdd2twjGACPYp) | The enclosure: 3D model, print files and assembly steps |
| [enclosure](enclosure) | Exported enclosure files |

## Next steps

1. **Owner sets up the Pi**, following the README from "Write the SD card".
2. **Work through the Pi checks** below and fix what they turn up.
3. **Owner measures the jumper wires**, then adjust the enclosure if needed and print it (see [Enclosure](#enclosure)).

The 65" TV is not an OLED (owner, 2026-12-26), so no burn-in protection is needed.

## Not yet verified on the Pi

- The Pi restarts normally after `setup.sh` edits the `/boot/firmware` line in `/etc/fstab`. This is the riskiest step; do it before there is history to lose.
- Sensor readings at 100 kHz, and recovery after unplugging and reconnecting it.
- Update speed with a full 8-hour graph. The three timings always logged at launch are with a nearly empty graph, so they say little. Look for later "painted screen" lines, which appear only for updates over 1 second.
- How noisy the dew point line looks with the real sensor. It moves little, so sensor noise shows more than on the humidity line.
- Readability from 15 feet, and whether the TV crops the edges.
- Export, then opening the file on the Mac.
- Screen shutoff (`swayidle` and `wlopm`), if used.
- The desktop icon: whether it starts directly or asks first, and whether its picture shows.
- Where the calendar opens in the export dialog.
- Anything specific to Python 3.13. All tests pass on 3.9 and 3.14, but 3.13 itself has not been tried.

## Enclosure

A desk dock that holds the Pi and keeps its heat away from the sensor. The master copy is the [3D Builds page](https://claude.ai/artifact/QZszhTjBQqdd2twjGACPYp), which is private to the owner. Its Build it tab has the print files, shopping list, and soldering, wiring and assembly steps. The [enclosure](enclosure) folder has exported print, STEP and source files. Export them again after any change on the page.

**Agreed with the owner:** sits on a desk or shelf, detachable sensor pod, 150 mm (6 in) jumper wires, M2.5 screws, printed on a Bambu Lab P1S. The Si7021 is the old board with two mounting holes.

**Three printed parts**, about 50 g of PETG in total, meant to print without supports:

- **Dock** (flat side down): the Adafruit 3252 Pi case tips under a hook at one end and snaps under a springy finger at the other. The HDMI adapter and both USB leads are held by cable ties. The SD card stays reachable.
- **Pod base** (flat side down): holds the sensor board upright and lifts off a post on the dock.
- **Pod cover** (roof down): louvred, except on the side facing the Pi.

**Things worth knowing**

- There is 80 mm of open air between the Pi case and the pod. Heat along the wires was estimated by hand at a few tenths of a degree at most, not simulated or measured.
- The wires run as two twisted pairs, because the owner had noise on the I2C lines in earlier builds: 3.3V with ground in the front holders, SDA with SCL in the back ones, 11 mm apart.
- Solder the sensor header with its **pins out the back**, opposite the sensor chip. Otherwise the board does not fit the pod.
- Snap off the strip over the GPIO pins in the Pi case lid.
- Use PETG, not PLA. The snap finger bends too far for PLA.

| Size | Value | Source |
|---|---|---|
| Pi case | 72 x 36 x 12.2 mm, 36.4 mm at the corner bumps | Measured by the owner |
| HDMI adapter | 28.5 mm long without the plug, 20.5 x 12.2 mm tapering to 13.6 x 8.5 mm | Measured by the owner |
| Jumper wires | 150 mm tip to tip, 14 mm plug ends | **Not measured** |
| Twisted pair | 2.6 mm thick | **Guess** |
| Port height in the Pi case, USB plug sizes | | **Guess** |

**Before printing,** the owner measures the jumpers: twisted length tip to tip, thickness of one twisted pair, and length of one plug end. Slack is only about 10 mm. The twisted length must be at least about 130 mm, and 140 mm or more is comfortable. If it is too short, shorten the arm (which brings the sensor closer to the Pi) or use longer jumpers.

**Print the dock first** as a fit test. Nothing has been printed, so check:

- The Pi case snaps in without forcing the finger.
- The HDMI adapter lines up with the Pi's port.
- The holders grip the wire pairs.
- Once running, whether the Pi's heat shows in the reading. This needs longer jumpers, to compare with the pod farther away.

## How the owner wants to work

- Claude designs, orchestrates and verifies. Sonnet 5.6 subagents implement.
- Agree requirements and show mockups before building something new.
- Check work into this repo.

## Things worth knowing

- **Mac Python:** `.venv` uses Apple's Python 3.9. Homebrew's Python 3.14 crashed as Qt started, but no longer does since the owner updated Homebrew (PyQt5 5.15.13). One crash remains there, on the Mac only: `--speed 60` with a space makes macOS open "60" as a file. Use `--speed=60`. Passing the full `sys.argv` to `QApplication` does not fix it.
- **Code limits:** Python 3.9 to 3.13, PyQt5 and the standard library only. The Pi has no network, so everything must already be in the Pi OS desktop image.
- **Direct sensor access is deliberate:** Linux's `si7020` driver holds the I2C clock, which the original Pi handles poorly. The owner's old sensor needed 5 kHz and had bit errors. If this one struggles, lower the bus speed first (see README).
- **Graph lines are drawn in short pieces on purpose.** One long line took about 8 times longer to draw.
- **No clock module, by choice.** The owner sets the OS time after a power loss, before launching the app.
- **A failed history save drops that 10-minute record.** The window shows the error and sampling continues.
- **Tests and screenshots:** `.venv/bin/python -m pytest -q` (about 15 seconds) and `.venv/bin/python tools/screenshots.py`.
- **Checking Pi OS details:** the design was checked against the `2026-12-25-raspios-trixie-armhf` image from downloads.raspberrypi.com. A different image may differ.

## Ideas set aside

- A standalone unit with the Adalogger M0 and a 128x64 OLED, as a separate future project.
