# Office temperature and humidity monitor: requirements

Status: **draft, awaiting approval** (2026-12-25)

Items marked *(proposed)* are suggested defaults that have not been explicitly confirmed.

## Purpose

1. Show the current office temperature and humidity, and their trend over the work day, readable from across the room.
2. Show the HVAC's cyclical patterns.
3. Keep a long-term record, so past conditions can be looked up and the effect of changes confirmed.

## Hardware and constraints

- Raspberry Pi Zero with header pins and no networking.
- Si7021 temperature and humidity sensor (Adafruit 3251) over I2C.
- Dedicated 1080p display through a mini HDMI to HDMI adapter.
- New project in Python. Nothing is reused from the earlier monitor.

## Sampling

- **S1** Read temperature and humidity every 10 seconds.
- **S2** Temperature and humidity each have an adjustable calibration offset. *(proposed)*
- **S3** If the sensor fails, show an obvious "no reading" state and leave a gap in the graph. Never present an old value as current. Recover without a restart when the sensor returns. *(proposed)*

## Display

- **D1** Full screen at 1920x1080, with current values large enough to read from far away. The [old monitor](docs/old-monitor.webp) is a guide to the general layout (large value above its graph), not a design to copy.
- **D2** Show current temperature (°F), relative humidity, and dew point as a smaller third value. *(units and dew point proposed)*
- **D3** Show separate temperature and humidity graphs, each with its minimum and maximum for the visible period. *(proposed)*
- **D4** Graphs cover a rolling 8 hours at full 10-second detail. The newest data is on the right and the oldest falls off the left.
- **D5** When less than 8 hours is available, the time axis scales so the available data fills the graph.
- **D6** The time axis shows the actual time of day, such as 9 AM, 10 AM, 11 AM, never sample counts. If the clock is not set, it falls back to elapsed time, such as "2h ago", instead of showing wrong times. *(fallback proposed)*
- **D7** The screen updates with every sample.
- **D8** The display stays on by default. A setting can turn it off after a chosen number of minutes, and a key press or mouse movement wakes it. *(wake method proposed)*
- **D9** Dark background, with an adjustable comfort range shaded on each graph: 68-76 °F and 30-60% humidity. *(proposed)*

- **D10** Values show one decimal place, since the sensor's accuracy doesn't support two. *(proposed)*
- **D11** The vertical axes scale to the visible data so small HVAC swings can be seen, with round-number labels. The comfort range is shaded only where it falls within that scale. *(proposed)*

## History

- **H1** Permanently store one record every 10 minutes (6 per hour).
- **H2** Each record holds the average, minimum and maximum for temperature and humidity, so short HVAC swings remain visible after compaction. *(min/max proposed)*
- **H3** Keep all records indefinitely. This is about 53,000 records a year.
- **H4** Export the history as CSV to the part of the SD card a Mac can read, at every startup and once a day. *(proposed)*
- **H5** Records carry the correct date and time (see C1).

## Clock

- **C1** A battery-backed DS3231 clock module on the sensor's I2C pins keeps the time while the Pi is unplugged. *(proposed, see decision 1)*
- **C2** The clock can be set without a network. *(proposed)*
- **C3** Times are US Central and adjust for daylight saving automatically. *(proposed)*

## Operation

- **O1** Start automatically at power-on, with no keyboard or login needed. *(proposed)*
- **O2** Tolerate being unplugged at any time, losing at most the current 10-minute record from the history. *(proposed)*
- **O3** The 8-hour graph starts fresh after a restart and grows as described in D5.
- **O4** The app and one plain-text settings file live on the Mac-readable part of the SD card. Updating means replacing files there.
- **O5** After flashing the card, setup needs no network on the Pi.
- **O6** Startup errors are logged to the Mac-readable part of the card. *(proposed)*
- **O7** The app also runs on a Mac with a simulated sensor.

## Out of scope

- Alerts
- Networking or remote access
- Browsing history on the monitor itself (use the CSV export)

## Development process

1. Requirements are approved.
2. Claude writes the design, which is also approved before implementation.
3. Claude splits the work into tasks and dispatches them to Sonnet 5.6 subagents.
4. Claude reviews each result against these requirements, runs the tests, and checks the screen at 1920x1080 on the Mac with simulated data.
5. Final acceptance is on the real Pi, sensor and display, which only the owner can do.

## Open decisions

1. **Clock module.** D6 and H5 need the correct time, and without a network the Pi loses it whenever it is unplugged. The alternative to a DS3231 is setting the clock by hand after every power loss.
2. **Viewing distance**, to size the text.
