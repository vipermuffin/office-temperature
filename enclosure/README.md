# Enclosure

A 3D-printed desk dock for the Pi Zero and the Si7021 sensor. See the Enclosure section of [HANDOFF.md](../HANDOFF.md#enclosure) for the design choices, and what is still a guess.

**The dock and sensor pod are printed and in use. The Pi cover is not printed yet.** Print it from `print/pi-cover.3mf`, after checking the three sizes listed in the handoff.

| Folder | Holds |
|---|---|
| [print](print) | `enclosure.3mf` has all four parts laid out for the Bambu Lab P1S with their wall and infill settings. `pi-cover.3mf` is the Pi cover alone. The STL files are the same parts one at a time, already the right way up, without settings. |
| [cad](cad) | STEP files for other CAD programs. `assembly.step` also has simplified models of the Pi, sensor, plugs and screws. |
| [source](source) | The editable design, as text. |

Print in PETG with 3 walls and 25% infill, without supports.

The Pi cover files, `enclosure.3mf`, `assembly.step` and the source were exported on 2026-12-28 from version `1798510716-b3d8`, and the other files on 2026-12-26 from version `1798307886-7d63`, of the [3D Builds page](https://claude.ai/artifact/QZszhTjBQqdd2twjGACPYp). The page is the master copy: change the design there, then export again. It also has the assembly and wiring steps.
