# Enclosure

A 3D-printed desk dock for the Pi Zero and the Si7021 sensor. It keeps the Pi's heat away from the sensor, with 80 mm of open air between them. All four parts are printed and in use.

## Files

| Folder | Holds |
|---|---|
| [print](print) | `enclosure.3mf` has all four parts laid out for the Bambu Lab P1S with their wall and infill settings. `pi-cover.3mf` is the Pi cover alone. The STL files are the same parts one at a time, already the right way up, without settings. |
| [cad](cad) | STEP files for other CAD programs. `assembly.step` also has simplified models of the Pi, sensor, plugs and screws. |
| [source](source) | The editable design, as text, from Claude's 3D Builds. |

The Pi cover files, `enclosure.3mf`, `assembly.step` and the source were exported on 2026-12-28 from version `1798511331-5766` of the design, and the other files on 2026-12-26 from version `1798307886-7d63`. The master copy is a [3D Builds page](https://claude.ai/artifact/QZszhTjBQqdd2twjGACPYp) that is private to the owner. After changing it, export the files again.

## Printing

Print in **PETG, not PLA**, with 3 walls and 25% infill, without supports. The snaps bend too far for PLA. The set takes about 100 g.

| Part | What it does |
|---|---|
| Dock | The Pi case tips under a hook at one end and snaps under a springy finger at the other. Cable ties hold the HDMI adapter and both USB leads. The SD card stays reachable. |
| Pod base | Holds the sensor board upright, and lifts off a post on the dock. |
| Pod cover | Vented, except on the side facing the Pi. |
| Pi cover | Snaps over the Pi end of the dock with five hooks. Two sprung arms hold the Pi case snug. Its roof vents are kept away from the sensor. |

## What else you need

- Adafruit 3252 Pi Zero case, with the strip over the GPIO pins snapped off its lid
- Si7021 board: the older version, with **two mounting holes**
- 4 M2.5 x 8 mm pan head screws
- 4 jumper wires, 150 to 200 mm (6 to 8 in). The dock was designed for 150 mm; the finished one uses about 8 in wires with a loop.
- 5 stick-on rubber feet, 10 mm across and at least 3.25 mm thick, so the Pi cover's hooks clear the desk
- 3 small cable ties, up to 3.6 mm wide
- Soldering iron, small Phillips screwdriver, side cutters

## Assembly

**Keep the power unplugged until the end.**

1. **Solder the header to the sensor** with its long pins out the **back**, opposite the white sensor chip. Otherwise the board does not fit the pod. Keep flux and heat off the chip.
2. **Screw the sensor to the pod base** with two screws, chip facing out. The screws cut their own thread; stop when they are snug.
3. **Lower the pod cover** over the sensor, notch toward the pins, and fix it from below with the other two screws.
4. **Push the wires onto the sensor** as two loosely twisted pairs: 3.3V with ground, and SDA with SCL. Leave the board's 3Vo pin empty.
5. **Stick the rubber feet** into the five round recesses under the dock.
6. **Put the SD card in, then snap the Pi case into the dock:** the end away from the SD card goes under the hook, then press the other end down until it clicks. The pins face the front.
7. **Set the pod on its post**, with the plugs toward the Pi.
8. **Wire the sensor to the Pi** as shown in the [main README](../README.md#wiring). Press the 3.3V and ground pair into the front wire holders, and the SDA and SCL pair into the back ones.
9. **Plug in the HDMI adapter, USB and power leads**, and hold each with a cable tie. Trim the ties.
10. **Snap the Pi cover on:** run the sensor wires through the tall slot, line up the cable openings at the back, lower it straight down and press near each hook. To take it off, lift the front edge first.

Place it out of the sun and away from the TV, vents and computers.

## Sizes it was designed around

| Item | Size |
|---|---|
| Pi case | 72 x 36 x 12.2 mm, 36.4 mm at the corner bumps |
| HDMI adapter | 28.5 mm long without the plug, 20.5 x 12.2 mm tapering to 13.6 x 8.5 mm |
| HDMI cable plug | Up to 22 x 12 mm |
| USB and power leads | 4.4 mm thick (openings 6.8 mm wide) |
| Top of the jumper wires | Up to 41 mm above the deck |

Other adapters, cables or cases may need changes to the design.
