# Office temperature and humidity monitor

A Raspberry Pi Zero shows the office temperature, humidity and dew point on a TV, with a graph of the last 8 hours. It keeps a record every 10 minutes that you can export to a spreadsheet. It needs no network.

![The monitor after a full day](docs/screenshots/full-day.png)

**Status:** finished and in use on a Pi Zero with a 65" TV. Its readings were within a few tenths of a °F of a trusted thermometer.

## What you need

- Raspberry Pi Zero with header pins
- Si7021 sensor (Adafruit 3251) and 4 jumper wires
- microSD card and a Mac that can read it
- TV, HDMI cable and a mini HDMI to HDMI adapter
- USB power supply for the Pi
- Optional: the [3D-printed dock](enclosure), which keeps the Pi's heat away from the sensor
- Keyboard and mouse. The Zero has **one USB data port** (the other is power only), so use an OTG adapter with a USB hub, or a wireless set with one receiver and an OTG adapter.

## Wiring

**Unplug the Pi first.** Power the sensor from **3.3V, not 5V**.

| Sensor | Pi pin |
|---|---|
| Vin (3.3V) | pin 1 |
| SDA (data) | pin 3 |
| SCL (clock) | pin 5 |
| GND (ground) | pin 6 |

Pin 1 is at the end of the header nearest the SD card, on the inner row. Pin 2 is beside it; pins 3 and 5 follow pin 1 on the same row.

## First-time setup

### 1. Write the SD card

This erases the card. In Raspberry Pi Imager on the Mac, choose:

- Device: **Raspberry Pi Zero**
- Operating system: **Raspberry Pi OS (32-bit)** with desktop. Not Lite, not 64-bit.
- In the customisation settings, set your **username, password, time zone and keyboard**. Wi-Fi is not needed.

### 2. Copy the app to the card

Take the card out and put it back in, so that a drive called `bootfs` appears. In Terminal, using the path to your copy of this project:

```bash
cd path/to/office-temperature
bash deploy/prepare-card.sh
```

If the card has another name, add its path at the end of the second command. When it finishes, eject the card:

```bash
diskutil eject /Volumes/bootfs
```

### 3. Start the Pi

Wire the sensor, insert the card, connect the TV, keyboard and mouse, then power up. The first start takes several minutes and may restart by itself. Wait for the desktop.

### 4. Run setup once

Open Terminal on the Pi and run:

```bash
bash /boot/firmware/office-monitor/setup.sh
```

It may ask for your password. When it finishes, restart:

```bash
sudo reboot
```

After the restart, running the setup command again is harmless and repeats the sensor check.

### 5. Set up the TV and screen

- Turn off the TV's automatic power-off (often called auto standby or eco).
- Set the picture size to **Just Scan**, **Screen Fit** or similar, so the edges are not cut off.
- Leave **Screen Blanking** off in the Pi's configuration tool.

## Daily use

The Pi has no clock that runs while it is unpowered. **After a power loss, set the time before starting the app.** Check the taskbar clock; if it is wrong, use your own date and 24-hour time:

```bash
sudo date -s "2027-03-01 09:00"
```

Then double-click **Office Monitor** on the desktop. The Pi asks what to do with the file; choose **Execute**. The app does not start by itself.

- The graph starts empty each time and grows to 8 hours.
- **Graph dew point** switches the graph from humidity to dew point, and the two values trade places. Click **Graph humidity** to switch back. The app remembers your choice.
- Close the window to stop. This saves the unfinished 10-minute record. Pulling the power loses at most that record.
- Shut the Pi down from the menu before unplugging it when you can.

## Exporting records

1. Click **Export…**, pick the From and To dates, then click **Export**.
2. Shut down the Pi and put the card in the Mac.
3. Open the `bootfs` drive, then `office-monitor`, then `exports`.
4. Copy the CSV file to your Mac, then eject the card.

Each record has the average, low and high of temperature (`temp_`), humidity (`rh_`) and dew point (`dew_`). A record appears once its 10-minute period has ended. Exporting the same dates again replaces the earlier file.

## Settings

Edit `office-monitor/settings.ini`, on the Pi (in `/boot/firmware`) or with the card in the Mac. Save it, then close and reopen the app.

| Setting | Meaning | Default |
|---|---|---|
| `temperature_offset_f` | Added to the temperature, in °F, to calibrate | 0.0 |
| `humidity_offset` | Added to the humidity, in %, to calibrate | 0.0 |
| `screen_off_minutes` | Turn the screen off after this long without keyboard or mouse use. 0 means never. | 0 |

## Updating the app

Shut down the Pi, put the card in the Mac, and run:

```bash
cd path/to/office-temperature
bash deploy/prepare-card.sh
diskutil eject /Volumes/bootfs
```

Your settings, exports and history are kept. You do not need to run setup again.

## Troubleshooting

### "No reading from the sensor"

Shut down, unplug, and check the four wires and solder joints. The app recovers by itself once the sensor answers. You can also run the setup command again for a sensor check.

### The log

The log is `~/office-monitor/monitor.log` (the previous one is `monitor.log.1`):

```bash
tail -n 50 ~/office-monitor/monitor.log
```

### Occasional bad reads

The app retries failed reads and counts them. To see the count:

```bash
grep -i retries ~/office-monitor/monitor.log
```

If it keeps climbing, shorten or re-seat the wires, or slow down the I2C bus. Run this once, then restart:

```bash
printf '\n[all]\ndtoverlay=\ndtparam=i2c_arm_baudrate=10000\n' >> /boot/firmware/config.txt
sudo reboot
```

### Slow screen updates

The log records how long the first three updates take, and later any that take over a second (at most once an hour):

```bash
grep "painted screen" ~/office-monitor/monitor.log
```

Readings are 10 seconds apart, so times near that are a problem.

### Other problems

- **"Already running":** look for the app in the taskbar.
- **Export says no permission:** run the setup command again, then restart.
- **The icon does nothing:** start it from Terminal to see the error:

```bash
cd /boot/firmware/office-monitor
PYTHONDONTWRITEBYTECODE=1 python3 -m office_monitor
```

- **The Pi does not start after setup:** setup changes one line of `/etc/fstab` and keeps the old file as `/etc/fstab.before-office-monitor`. The Mac cannot read that part of the card, so the simple fix is to write the card again. This erases the history.

## Where things are kept

| What | Where |
|---|---|
| App and `settings.ini` | `office-monitor/` on the boot drive (`/boot/firmware/office-monitor` on the Pi) |
| Exports | `office-monitor/exports/` on the boot drive |
| History | `~/office-monitor/history.db` on the Pi; the Mac cannot read this part of the card |
| Graph choice | `~/office-monitor/graph.txt` on the Pi |
| Log | `~/office-monitor/monitor.log` on the Pi |

Writing the card again erases the history, so export first.

## Trying it on a Mac

Use Apple's `/usr/bin/python3`. Homebrew's Python 3.14 also works, but only if you write `--speed=60` with the equals sign: with a space, macOS takes the `60` for a file to open and the app crashes.

```bash
cd path/to/office-temperature
/usr/bin/python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install PyQt5 pytest
.venv/bin/python -m office_monitor --simulate
```

To run the simulated clock 60 times faster:

```bash
.venv/bin/python -m office_monitor --simulate --speed=60
```

Simulated history is kept in `~/office-monitor/simulated`, and simulated exports in `exports/simulated` in the project.

## Running the tests

```bash
cd path/to/office-temperature
.venv/bin/python -m pytest -q
```

The design is in [DESIGN.md](DESIGN.md) and the requirements in [REQUIREMENTS.md](REQUIREMENTS.md).
