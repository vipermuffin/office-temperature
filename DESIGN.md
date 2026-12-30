# Office temperature and humidity monitor: design

Status: **approved** (2026-12-26)

Implements [REQUIREMENTS.md](REQUIREMENTS.md) (IDs in brackets) and the screens in [docs/mockups](docs/mockups).

## Platform

| Part | Choice |
|---|---|
| Pi OS | Raspberry Pi OS with desktop, 32-bit (Trixie, image dated 2026-12-25). Includes Python 3.13 and PyQt5, so nothing needs downloading on the Pi [O5]. |
| UI | PyQt5 widgets, with the graph drawn by our own code using QPainter. No charting library. |
| Storage | SQLite, from Python's standard library |
| Computer | The same PyQt5 code, with a simulated sensor. Developed on a Mac with Python 3.9, so code must run on Python 3.9 through 3.13. It should also run on Windows, but that is not tested. |

PyQt5 is the only dependency outside the standard library.

## Structure

```
office_monitor/
  __main__.py     start-up and command-line options (--simulate)
  config.py       read and validate settings.ini
  sensor.py       Si7021 and simulated sensor
  readings.py     Reading type, dew point, 8-hour window
  history.py      SQLite storage, 10-minute records, CSV export
  scales.py       axis ranges and tick marks
  graph.py        graph widget
  window.py       main window and fault state
  export.py       export dialogs
  display.py      screen shutoff
settings.ini
deploy/
  prepare-card.sh   run on a computer: copies the app and enables I2C
  setup.sh          run once on the Pi
tests/
```

Everything except `graph`, `window` and `export` is free of UI code, so it can be tested without a screen.

## Sensor [S1-S3]

- A Qt timer fires every 10 seconds, and each reading takes under 100 ms.
- The app talks to the sensor directly through `/dev/i2c-1` using only the standard library: address 0x40, with separate "no hold" commands for humidity (0xF5) and temperature (0xF3), and a short wait before reading each result.
- **Bus speed:** 100 kHz, the Pi's default. The sensor supports up to 400 kHz. It can be lowered with one line in `config.txt`, such as `dtparam=i2c_arm_baudrate=10000`, without changing the app.
- **Bit errors:** both values are sent with an 8-bit checksum, and a value that fails it is never used. The checksum catches every 1, 2 and 3-bit error. An all-zero reply passes the checksum, so readings outside the sensor's physical range are rejected too.
- The app does not use the 0xE0 shortcut for temperature, because that reply has no checksum.
- **Why not the kernel driver:** Linux has one (`si7020`), but it makes the sensor hold the I2C clock while measuring, which the original Pi's I2C hardware is known to handle poorly. It also only finds a sensor present at boot. Direct access avoids both, so the app recovers if the sensor is unplugged and reconnected.
- Humidity is limited to 0-100%, then calibration offsets are applied, then dew point is calculated (Magnus formula).
- A failed read is tried up to 3 times. If all fail, the reading is recorded as missing and the fault screen shows. The next good reading clears it. Retries are counted in the log, so an unreliable connection is noticeable even when every reading succeeds.
- The simulated sensor produces HVAC-like cycles, and can be told to fail so the fault screen can be tested.

## Live window [D4-D7, O3]

- Holds the last 8 hours of 10-second readings in memory only (up to 2,880), including missing ones. It starts empty at each launch.
- The time axis runs from the oldest reading to now, so it grows until it reaches 8 hours. For the first minute it spans one minute.
- Time ticks fall on round clock times (1, 2, 5, 10, 15, 30 or 60 minutes), with at most 9 labels.
- If the OS clock is changed while the app is running, existing readings shift by the same amount, so the graph stays continuous.

## Vertical axes [D11]

1. Take each measurement's visible minimum and maximum, and add the cushion (0.5 °F or 1%).
2. Try 4 to 7 intervals. For each, find the smallest allowed step per axis that covers its range when starting on a multiple of that step. Steps are 0.5, 1, 2, 5, 10 °F and 1, 2, 5, 10, 20%.
3. Use the interval count where the data fills the most of both axes. Both axes then share gridlines.

The axis is recalculated with each reading. To avoid flicker, it changes only when data no longer fits, or when a new scale would be clearly tighter.

## Screen [D1-D3, D9, D10, D14, D15]

- A maximized normal window, leaving the taskbar visible.
- Layout, sizes and colors follow the mockups: temperature `#e76624`, humidity `#338ced`, background `#191919`. Sizes scale with the window.
- The display is a 65" TV, about 34 pixels per inch at 1080p. Current values are about 4.5" tall and axis numbers about 0.9", well above what 15 feet needs.
- Content stays at least 40 pixels from the edges. The TV should be set to show the full picture ("Just Scan", "Screen Fit" or similar) so it does not crop them.

## Dew point graph [D16-D19, H8] (approved 2026-12-26)

- Screens: [humidity with the button](docs/mockups/6-humidity-with-toggle.png) and [dew point](docs/mockups/7-dew-point.png).
- Dew point is worked out once per reading and kept with it. Recalculating up to 2,880 values at every update would waste time on a Pi Zero.
- `scales.py` applies one set of rules per measurement, so dew point uses the temperature rules without the 0-100 limit. Switching picks fresh axes instead of keeping the previous ones.
- The choice is kept in a small file in `~/office-monitor/`, not in `settings.ini`, which only the owner edits. If it is missing or unreadable, humidity is shown. A failed save is logged and does not interrupt the app.
- The history table and the CSV gain `dew_avg_f, dew_min_f, dew_max_f`, after the humidity columns. No real history exists yet, but the simulated database does, so an older database gets the new columns added and its old records show them blank.

## Screen shutoff [D8]

The Pi's own blanking option is on/off with a fixed 10 minutes, so it cannot meet D8 by itself. Instead, `settings.ini` has `screen_off_minutes`, default 0 (always on). When it is above 0, the app starts the same OS tools the Pi's option uses (`swayidle` and `wlopm`) with that time, and stops them when it exits. Keyboard or mouse activity wakes the screen. The Pi's own blanking option stays off.

## History [H1-H5, H7, O2]

- Stored in `~/office-monitor/history.db` on the main partition.
- Readings are grouped into 10-minute periods on the clock (:00, :10, :20 and so on). Each finished period becomes one record: start time (UTC), number of readings, and average, minimum and maximum of temperature, humidity and dew point. A period with no good readings has no record.
- A normal exit saves the partial period. A power cut loses at most that period.
- Each record is written as one fully synced transaction, which protects the database from power cuts and limits card wear to six writes an hour.
- Restarting within a period creates a second record for it. The reading counts show what happened.

## Export [H4, H7]

- The dialog offers the dates that have records, defaulting to the last 7 days, and shows the record count.
- Dates are local and inclusive. Columns: `start_local, start_utc, readings, temp_avg_f, temp_min_f, temp_max_f, rh_avg, rh_min, rh_max, dew_avg_f, dew_min_f, dew_max_f`.
- Files go to `office-monitor/exports/` on the boot partition. They are written under a temporary name and then renamed, so a partial file never looks complete.
- If there is too little free space or the write fails, the dialog says so. The history is not affected.

## Settings and errors [S2, O4, O6]

`settings.ini` sits beside the app: `temperature_offset_f`, `humidity_offset`, `screen_off_minutes`. An invalid value shows a message naming the setting, and the default is used.

Errors are logged to `~/office-monitor/monitor.log`, limited to about 1 MB. An unexpected error also shows a message on screen.

## Installing and updating [O1, O4, O5]

**First time**
1. Flash the OS with Raspberry Pi Imager, setting the username, password and time zone.
2. On the computer, run `deploy/prepare-card.sh` (in Git Bash on Windows). It checks that the card is a Pi boot partition, copies the app to it and turns on I2C in `config.txt`.
3. Wire the sensor to the Pi: 3.3V (pin 1), SDA (pin 3), SCL (pin 5), ground (pin 6).
4. Start the Pi, then run `bash /boot/firmware/office-monitor/setup.sh` once and restart. It loads the I2C device module, creates the desktop icon, and makes the boot partition writable by the desktop user.

**Security note:** that last step is needed for exports, because the OS lets only the administrator write there. It also means programs run by that user could change boot files. That is a reasonable trade on a Pi with no network.

**Updates:** run `prepare-card.sh` again. It replaces the app but keeps `settings.ini` and exports. The app runs directly from the boot partition, so there is no second install step.

## Implementation plan

Each task goes to a Sonnet 5.6 subagent with its tests. Claude reviews the code and runs the tests before the next stage begins.

| Stage | Task | Files |
|---|---|---|
| 1 (in parallel) | A. Readings, dew point, sensor, simulator | `readings.py`, `sensor.py` |
| | B. History and CSV export | `history.py` |
| | C. Axis scales | `scales.py` |
| | D. Settings and screen shutoff | `config.py`, `display.py` |
| 2 | E. Graph, window, fault screen, export dialogs | `graph.py`, `window.py`, `export.py`, `__main__.py` |
| 3 | F. Card preparation, Pi setup, README | `deploy/`, `README.md` |

Shared types and function signatures are fixed by Claude before stage 1, so the parallel tasks fit together.

## Verification

- **On the development computer (a Mac):** automated tests, screenshots of every screen at 1920x1080 compared with the mockups, a sped-up simulation of more than 8 hours, and a forced stop while records are being written.
- **On the Pi (owner):** sensor readings, unplugging and reconnecting the sensor, readability on the TV, an export opened on the Mac, and responsiveness. All passed on 2026-12-29; see [HANDOFF.md](HANDOFF.md).

**Drawing speed:** Qt is slow at drawing 8 hours as one long line, so the graph draws it in short joined pieces. That cut a full graph repaint on the Mac from about 37 ms to 5 ms, with every reading still drawn. On the Pi Zero, a few updates with a full graph took just over a second, well within the 10 seconds between readings. The app logs how long its first three updates take, and any later one over a second.
