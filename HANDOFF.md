# Handoff: office temperature and humidity monitor

Written 2026-12-26, at the end of the session that designed and built the first version. Updated the same day with the enclosure design, and on 2026-12-28 after the owner assembled the unit.

## Where things stand

**The unit is assembled and running on the Pi.** On 2026-12-28 the owner reported that everything looks nice and seems to be working as expected. `setup.sh` ran and the Pi restarted normally afterwards. The Pi cover is designed but not printed. What is left is in [Open items](#open-items).

The app, SD card scripts and README are written, reviewed and committed on `main` (local repo, no remote). All 252 tests passed on the Mac when the dew point graph (D16 to D19, H8) was added.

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

The owner is running the unit overnight and printing the Pi cover, then will start a new session with the answers.

1. **Go through [Open items](#open-items) with the owner.** Record each answer here and fix what they turn up.
2. **Record the enclosure as built**: the real sizes where the tables below say "Not measured" or "Guess".

The 65" TV is not an OLED (owner, 2026-12-26), so no burn-in protection is needed.

## Open items

**Already done:** `setup.sh`, including its edit to the `/boot/firmware` line in `/etc/fstab`, and a normal restart afterwards (owner, 2026-12-28).

### After the overnight run, before fitting the cover

Commands run in Terminal on the Pi.

| # | Question | How to check |
|---|---|---|
| 1 | Does the screen still update promptly with a full 8-hour graph? | `grep "painted screen" ~/office-monitor/monitor.log`. The first three lines after each launch are with a nearly empty graph, so they say little. Later lines appear only for updates over 1 second, at most once an hour. None is good; times near 10 seconds are a problem. |
| 2 | Are there bad sensor reads? Was the I2C speed changed from 100 kHz? | `grep -i retries ~/office-monitor/monitor.log`. A count that keeps climbing is a problem (see the README). |
| 3 | How noisy does the dew point line look? | Look at the 8-hour graph. It moves little, so sensor noise shows more than on the humidity line. |
| 4 | Does the reading agree with a trusted thermometer? | Put it beside the sensor pod and let both settle. Write down both temperatures, as the baseline for the cover. |
| 5 | Do readings resume after the sensor is disconnected? | Pull only the yellow SCL wire off the sensor for about a minute, then put it back. |
| 6 | Does an export open properly on the Mac? Where does the calendar open in the export dialog? | Follow "Exporting records" in the README. |

### Once the Pi cover is printed

| # | Question | How to check |
|---|---|---|
| 7 | Does it fit? | All five hooks click, no wire is pinched, and the cable tie heads clear it. Tie heads were not in the model. |
| 8 | Do the hooks clear the desk? | With the 3.25 mm feet on, the dock should sit flat without rocking. If the hooks touch, stack two feet. |
| 9 | Do the snaps and arms feel right? | The Pi case should no longer be loose, and the cover should come off by hand, front edge first. |
| 10 | Does the cover change the temperature reading? | Repeat item 4 with the cover on, after a few hours. Compare the difference from the thermometer, not the temperatures themselves, since the room changes. |

### Whenever convenient

| # | Question |
|---|---|
| 11 | Can it be read from 15 feet, and does the TV crop the edges? |
| 12 | Does the desktop icon start the app directly or ask first, and does its picture show? |
| 13 | Does screen shutoff work (`swayidle` and `wlopm`), if used? |
| 14 | Has anything failed that could be specific to Python 3.13? The tests were run on 3.9 and 3.14, not 3.13. |
| 15 | How long are the twisted jumper wires tip to tip, how thick is one twisted pair, and how long is one plug end? Needed only for a reprint of the dock. |

## Enclosure

A desk dock that holds the Pi and keeps its heat away from the sensor. The master copy is the [3D Builds page](https://claude.ai/artifact/QZszhTjBQqdd2twjGACPYp), which is private to the owner. Its Build it tab has the print files, shopping list, and soldering, wiring and assembly steps. The [enclosure](enclosure) folder has exported print, STEP and source files. Export them again after any change on the page.

**Agreed with the owner:** sits on a desk or shelf, detachable sensor pod, 150 mm (6 in) jumper wires, M2.5 screws, printed on a Bambu Lab P1S. The Si7021 is the old board with two mounting holes.

**Three printed parts**, about 50 g of PETG in total, designed to print without supports:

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

**Assembled by 2026-12-28.** The dock was printed as designed and everything fits, though the Pi case sits slightly loose (owner, 2026-12-28). The owner has not given the jumper wire measurements. For any reprint: slack is only about 10 mm, and the twisted length must be at least about 130 mm (140 mm or more is comfortable).

Whether the Pi's heat shows in the reading is still open (items 4 and 10). If it seems to, longer jumpers would allow a comparison with the pod farther away.

### Pi cover

Designed on 2026-12-28 and **not printed yet**. A vented cover that snaps over the Pi end of the dock as already printed, about 51 g of PETG, printed roof down without supports.

**Agreed with the owner:** cover the whole Pi end, with vents; keep the cable ties; arms hold only the Pi case, not the cords.

- Five hooks catch the deck's bottom edge and reach 2 mm below it. The owner is adding 3.25 mm rubber feet. In their 1 mm recesses they lift the dock about 2.25 mm, which is just enough. Two stacked feet would give more room.
- Two sprung arms press lightly on the case's back rim, to take up the looseness.
- The roof vents are kept away from the sensor. The side facing the sensor is solid except for the wire slot, a gap above the sensor arm and thin slits beside the hooks.
- Simulated on the computer, not measured: about 14 N to push on and 19 N to pull off, or 11 N on a loose print. Each arm presses with under 1 N, and less as the plastic relaxes over the years.
- Not simulated: whether the cover changes the temperature reading (item 10).

**Sizes it was set to** (owner, 2026-12-28):

| Size | Allowed | Source |
|---|---|---|
| Top of the jumper wires above the deck | 41 mm, plus 1 mm to the roof | Wires measured about 24 mm above the Pi. Taken as above its case, that is 40.2 mm above the deck. |
| HDMI cable plug, width x height | 22 x 12 mm (opening 25 mm wide) | Checked by the owner |
| USB and power lead thickness | 4.4 mm (openings 6.8 mm wide) | Checked by the owner |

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
