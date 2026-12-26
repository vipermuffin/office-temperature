# Office temperature and humidity monitor: requirements

Status: **approved** (2026-12-26). Items marked *(proposed)* were accepted as written.

**Added and approved 2026-12-26:** the dew point graph (D16 to D19, H8). Where it differs from D2, D3, D11 or D14, the new items apply.

## Purpose

1. Show the current office temperature and humidity, and their trend over the work day, readable from across the room.
2. Show the HVAC's cyclical patterns.
3. Keep a long-term record, so past conditions can be looked up and the effect of changes confirmed.

## Hardware and constraints

- Raspberry Pi Zero with header pins and no networking.
- Si7021 temperature and humidity sensor (Adafruit 3251) over I2C.
- Dedicated 65" TV at 1080p through a mini HDMI to HDMI adapter.
- New project in Python. Nothing is reused from the earlier monitor.

## Sampling

- **S1** Read temperature and humidity every 10 seconds.
- **S2** Temperature and humidity each have an adjustable calibration offset. *(proposed)*
- **S3** If the sensor fails, show an obvious "no reading" state and leave a gap in the graph. Never present an old value as current. Recover without a restart when the sensor returns. *(proposed)*

## Display

- **D1** The app is a desktop window that fills the 1920x1080 screen apart from the taskbar, which stays visible and shows the time. The [old monitor](docs/old-monitor.webp) is a guide to the general layout (large value above its graph), not a design to copy.
- **D2** Show current temperature (°F), relative humidity, and dew point as a smaller third value. *(units and dew point proposed)*
- **D3** One graph shows both temperature and relative humidity, with a temperature axis on one side and a humidity axis on the other. Each line's color matches its axis and its current value. Dew point is not graphed. *(color matching proposed)*
- **D14** The minimum and maximum for the visible period are shown for temperature and humidity. *(proposed)*
- **D15** Current values are easy to read from 15 feet, and axis labels are legible from there.
- **D4** Graphs cover a rolling 8 hours at full 10-second detail. The newest data is on the right and the oldest falls off the left.
- **D5** When less than 8 hours is available, the time axis scales so the available data fills the graph.
- **D6** The time axis shows the time of day, such as 9 AM, 10 AM, 11 AM, never sample counts.
- **D7** The screen updates with every sample.
- **D8** The display stays on by default. An app setting can turn it off after a chosen number of minutes, and keyboard or mouse activity wakes it. (Revised 2026-12-26: the Pi's own blanking option only offers a fixed 10 minutes.)
- **D9** Dark background. *(proposed)*
- **D10** Values show one decimal place.
- **D11** Each vertical axis scales to the minimum and maximum of the visible window, plus a cushion, then rounds outward to a tick mark.
  - Temperature: 0.5 °F cushion. Ticks are 0.5 °F apart at minimum, stepping up to 1, 2 or 5 °F as the range grows, always on round values.
  - Humidity: the same approach with a 1% cushion and ticks at least 1% apart. *(proposed)*
  - Both axes share the same horizontal gridlines. *(proposed)*

### Dew point graph

- **D16** A button switches the graph's second line between humidity and dew point. Temperature is always graphed. The button names what it switches to: "Graph dew point" or "Graph humidity". It sits left of Export. *(wording and position proposed)*
- **D17** While dew point is graphed, it trades places with humidity: dew point becomes the large blue middle value with its low and high, and humidity becomes the smaller white third value.
- **D18** The dew point axis follows the temperature rules in D11 (0.5 °F cushion, the same tick steps). It has its own range on the right side and shares the gridlines.
- **D19** Switching takes effect at once for the whole visible window, with no data lost. The app remembers the choice the next time it starts, and shows humidity the first time. *(proposed)*

## History

- **H1** Permanently store one record every 10 minutes (6 per hour).
- **H2** Each record holds the average, minimum and maximum for temperature and humidity, so short HVAC swings remain visible after compaction. *(min/max proposed)*
- **H3** Keep all records indefinitely. This is about 53,000 records a year.
- **H4** Export a chosen date range to CSV on demand, from an Export button in the app. There are no automatic exports. *(button proposed)*
- **H7** Records are stored on the main, larger part of the SD card. Exports are saved to the part a Mac can read. *(export location proposed)*
- **H8** *(proposed)* Each record and export also holds the average, minimum and maximum dew point. They cannot be worked out exactly later from the other values.
- **H5** Records carry the date and time from the OS clock.

## Clock

- **C1** There is no clock module, and approximate time is acceptable.
- **C2** The app reads the time and time zone from the OS and has no clock settings of its own. The owner checks the OS time after a power loss, before launching the app.

## Operation

- **O1** The owner launches the app by hand from a desktop icon. It does not start automatically. *(icon proposed)*
- **O2** Tolerate being unplugged at any time, losing at most the current 10-minute record from the history. *(proposed)*
- **O3** The 8-hour graph starts fresh each time the app is launched and grows as described in D5.
- **O4** The app and one plain-text settings file live on the Mac-readable part of the SD card. Updating means replacing files there.
- **O5** After flashing the card, setup needs no network on the Pi.
- **O6** Errors are shown on screen and written to a log file. *(proposed)*
- **O7** The app also runs on a Mac with a simulated sensor, for development and trying out changes.

## Out of scope

- Alerts and comfort range shading
- Networking or remote access
- Browsing history on the monitor itself (use the CSV export)
- Starting automatically at power-on

## Development process

1. Requirements are approved.
2. Claude writes the design, which is also approved before implementation.
3. Claude splits the work into tasks and dispatches them to Sonnet 5.6 subagents.
4. Claude reviews each result against these requirements, runs the tests, and checks the screen at 1920x1080 on the Mac with simulated data.
5. Final acceptance is on the real Pi, sensor and display, which only the owner can do.

## Open decisions

None.
