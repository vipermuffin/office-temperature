#!/bin/bash
# Run once on the Pi, as the desktop user (not with sudo):
#
#   bash /boot/firmware/office-monitor/setup.sh
#
# Safe to run again.
#
# FOR TESTS ONLY: OFFICE_MONITOR_TEST_ROOT=<folder> puts <folder> in front of
# the system paths, never uses sudo, skips the platform checks and only prints
# the commands that would change the running system.
set -eu
set -o pipefail

die() {
    printf '\nError: %s\n' "$1" >&2
    exit 1
}

ROOT="${OFFICE_MONITOR_TEST_ROOT:-}"
SUDO=sudo
if [ -n "$ROOT" ]; then
    [ -d "$ROOT" ] || die "OFFICE_MONITOR_TEST_ROOT is not a folder."
    printf 'TEST MODE: working inside %s\n' "$ROOT"
    SUDO=""
fi

FSTAB="$ROOT/etc/fstab"
MODULES="$ROOT/etc/modules-load.d/office-monitor.conf"
I2C_DEVICE="$ROOT/dev/i2c-1"

# Commands that change the running system.
system_change() {
    if [ -n "$ROOT" ]; then
        printf '(test) would run: %s\n' "$*"
    else
        $SUDO "$@"
    fi
}

# --- Checks ------------------------------------------------------------------

[ "$(id -u)" -ne 0 ] || die "Do not run this as root or with sudo. Run: bash /boot/firmware/office-monitor/setup.sh"

if [ -z "$ROOT" ]; then
    [ "$(uname -s)" = Linux ] || die "This script is for the Raspberry Pi. On your computer, use deploy/prepare-card.sh."
    grep -q ' /boot/firmware ' /proc/mounts 2>/dev/null ||
        die "/boot/firmware is not mounted, so this does not look like Raspberry Pi OS. Nothing was changed."
fi

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
[ -f "$APP_DIR/office_monitor/__main__.py" ] ||
    die "The app is not next to this script. Run prepare-card.sh on your computer again."

python3 -c 'import PyQt5.QtWidgets' >/dev/null 2>&1 ||
    die "Python on this Pi cannot use PyQt5. Flash the card again with 'Raspberry Pi OS (32-bit)' with desktop (not Lite), then repeat the setup."

USER_NAME="$(id -un)"
USER_ID="$(id -u)"
GROUP_ID="$(id -g)"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

explained=no
explain_sudo() {
    if [ "$explained" = no ]; then
        printf '\nSome steps change system files, so you may be asked for your password.\n'
        printf 'It is the one you chose for this Pi. Nothing shows while you type it.\n\n'
        explained=yes
    fi
}

# --- 1. Make the boot partition writable by this user (for exports) ----------
# A broken fstab can stop the Pi from starting, so the new file is built aside,
# checked, and swapped into place in one step.

[ -f "$FSTAB" ] || die "$FSTAB was not found. Nothing was changed."

# Writes the new fstab to stdout. Only the options of the /boot/firmware line
# change. Exit 3: not exactly one such line. Exit 4: it does not have 6 fields.
edit_fstab() {
    LC_ALL=C awk -v uid="$USER_ID" -v gid="$GROUP_ID" '
        $1 !~ /^#/ && $2 == "/boot/firmware" {
            found++
            if (NF != 6) { bad = 1; print; next }
            count = split($4, options, ",")
            kept = ""; uids = 0; gids = 0; good = 0
            for (i = 1; i <= count; i++) {
                if (options[i] ~ /^uid=/) { uids++; if (options[i] == "uid=" uid) good++; continue }
                if (options[i] ~ /^gid=/) { gids++; if (options[i] == "gid=" gid) good++; continue }
                kept = kept (kept == "" ? "" : ",") options[i]
            }
            if (uids == 1 && gids == 1 && good == 2) { print; next }
            kept = kept (kept == "" ? "" : ",") "uid=" uid ",gid=" gid
            rest = $0
            head = ""
            for (i = 1; i <= 3; i++) {
                match(rest, /^[ \t]*[^ \t]+[ \t]+/)
                head = head substr(rest, 1, RLENGTH)
                rest = substr(rest, RLENGTH + 1)
            }
            match(rest, /^[^ \t]+/)
            print head kept substr(rest, RLENGTH + 1)
            next
        }
        { print }
        END { if (found != 1) exit 3; if (bad) exit 4 }
    ' "$FSTAB"
}

status=0
edit_fstab > "$WORK/fstab" || status=$?
case "$status" in
    0) ;;
    3) die "$FSTAB does not have exactly one line for /boot/firmware. Nothing was changed." ;;
    4) die "The /boot/firmware line in $FSTAB does not have the usual 6 fields. Nothing was changed." ;;
    *) die "Could not work out the new $FSTAB. Nothing was changed." ;;
esac
# awk always ends the last line; keep the file as it was.
if [ "$(tail -c 1 "$FSTAB" | wc -l)" -eq 0 ]; then
    size="$(wc -c < "$WORK/fstab")"
    head -c $((size - 1)) "$WORK/fstab" > "$WORK/fstab.cut"
    mv "$WORK/fstab.cut" "$WORK/fstab"
fi

# True unless findmnt finds the new file worse than the current one.
findmnt_accepts() {
    command -v findmnt >/dev/null 2>&1 || return 0
    findmnt --verify --tab-file "$1" >/dev/null 2>&1 && return 0
    findmnt --verify --tab-file "$WORK/original" >/dev/null 2>&1 && return 1
    [ "$(findmnt --verify --tab-file "$1" 2>&1 | tail -n 1 || true)" = \
      "$(findmnt --verify --tab-file "$WORK/original" 2>&1 | tail -n 1 || true)" ]
}

# True if only the options of the one /boot/firmware line differ.
only_boot_options_differ() {
    [ "$(wc -l < "$FSTAB")" -eq "$(wc -l < "$WORK/fstab")" ] || return 1
    number="$(LC_ALL=C awk '$1 !~ /^#/ && $2 == "/boot/firmware" { print NR }' "$FSTAB")"
    sed "${number}d" "$FSTAB" > "$WORK/others.old"
    sed "${number}d" "$WORK/fstab" > "$WORK/others.new"
    cmp -s "$WORK/others.old" "$WORK/others.new" || return 1
    LC_ALL=C awk -v number="$number" '
        NR == number { ok = (NF == 6 && $2 == "/boot/firmware") }
        END { exit ok ? 0 : 1 }
    ' "$WORK/fstab"
}

if cmp -s "$FSTAB" "$WORK/fstab"; then
    printf 'The boot partition is already set up for exports.\n'
else
    cat "$FSTAB" > "$WORK/original"
    only_boot_options_differ || die "The new $FSTAB failed its safety check. Nothing was changed."
    findmnt_accepts "$WORK/fstab" || die "The new $FSTAB was rejected by findmnt. Nothing was changed."

    explain_sudo
    new="$FSTAB.office-monitor.new"
    previous="$FSTAB.office-monitor.previous"
    if [ ! -e "$FSTAB.before-office-monitor" ]; then
        $SUDO cp -p "$FSTAB" "$FSTAB.before-office-monitor"
    fi
    $SUDO cp -p "$FSTAB" "$previous"
    # Copying first gives the new file the same owner and mode as the old one.
    $SUDO cp -p "$FSTAB" "$new"
    $SUDO tee "$new" < "$WORK/fstab" >/dev/null
    if ! cmp -s "$new" "$WORK/fstab"; then
        $SUDO rm -f "$new" "$previous"
        die "Could not write the new $FSTAB. The old one is unchanged."
    fi
    sync
    $SUDO mv -f "$new" "$FSTAB"
    sync
    if ! cmp -s "$FSTAB" "$WORK/fstab" || ! findmnt_accepts "$FSTAB"; then
        $SUDO mv -f "$previous" "$FSTAB"
        sync
        die "The new $FSTAB did not check out, so the old one was put back."
    fi
    $SUDO rm -f "$previous"
    printf 'Set up the boot partition for exports (old file: %s.before-office-monitor).\n' "$FSTAB"
fi

# --- 2. I2C ------------------------------------------------------------------

if [ "$(cat "$MODULES" 2>/dev/null || true)" != i2c-dev ]; then
    explain_sudo
    $SUDO mkdir -p "$(dirname "$MODULES")"
    printf 'i2c-dev\n' | $SUDO tee "$MODULES" >/dev/null
    printf 'Set the I2C device driver to load at every start.\n'
fi

if [ ! -e "$I2C_DEVICE" ]; then
    explain_sudo
    system_change modprobe i2c-dev || printf 'Could not load the I2C driver now; it loads at the next start.\n'
    if [ -z "$ROOT" ] && command -v udevadm >/dev/null 2>&1; then
        udevadm settle --timeout=5 || true
    fi
fi

case " $(id -nG "$USER_NAME") " in
    *" i2c "*) ;;
    *)
        explain_sudo
        if system_change usermod -a -G i2c "$USER_NAME"; then
            printf 'Gave %s permission to use I2C (takes effect after a restart).\n' "$USER_NAME"
        else
            printf 'WARNING: could not add %s to the i2c group.\n' "$USER_NAME"
        fi
        ;;
esac

# --- 3. Desktop icon ---------------------------------------------------------

cat > "$WORK/office-monitor.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=Office Monitor
Comment=Office temperature and humidity
Exec=env PYTHONDONTWRITEBYTECODE=1 python3 -m office_monitor
Path=$APP_DIR
Icon=utilities-system-monitor
Terminal=false
Categories=Utility;
ENTRY

desktop=""
if command -v xdg-user-dir >/dev/null 2>&1; then
    desktop="$(xdg-user-dir DESKTOP || true)"
fi
# xdg-user-dir answers with the home folder when no desktop folder is set.
if [ -z "$desktop" ] || [ "${desktop%/}" = "${HOME%/}" ]; then
    desktop="$HOME/Desktop"
fi
for folder in "$HOME/.local/share/applications" "$desktop"; do
    mkdir -p "$folder"
    cp "$WORK/office-monitor.desktop" "$folder/office-monitor.desktop"
    chmod 755 "$folder/office-monitor.desktop"
done
printf "Created the 'Office Monitor' icon on the desktop and in the menu.\n"

# --- 4. Try the sensor -------------------------------------------------------

printf '\nSensor check:\n'
if [ ! -e "$I2C_DEVICE" ]; then
    printf '  The sensor cannot be tried yet. Restart, then run this script again to test it.\n'
    printf '  If it still says this, I2C is off: run prepare-card.sh on your computer again.\n'
elif [ ! -r "$I2C_DEVICE" ] || [ ! -w "$I2C_DEVICE" ]; then
    printf '  The sensor cannot be tried until after a restart (no permission yet).\n'
else
    if ! (cd "$APP_DIR" && PYTHONPATH="$APP_DIR" PYTHONDONTWRITEBYTECODE=1 python3 -c '
import sys
from pathlib import Path
from office_monitor import config
from office_monitor.sensor import Si7021

settings = config.load(Path("settings.ini"))[0]
sensor = Si7021(settings.temperature_offset_f, settings.humidity_offset, sys.argv[1])
try:
    temperature, humidity = sensor.read()
except Exception as error:
    print("  " + str(error))
    sys.exit(1)
print("  The sensor works: the temperature is %.1f F and the humidity is %.1f%%."
      % (temperature, humidity))
' "$I2C_DEVICE"); then
        printf '\n  The sensor did not answer. Shut down and unplug the Pi, then check the wires:\n'
        printf '    3.3V to pin 1 (not 5V)\n    SDA to pin 3\n    SCL to pin 5\n    ground to pin 6\n'
        printf '  Check the solder joints too, then run this script again.\n'
    fi
fi

printf '\nSetup is finished. Now restart the Pi:\n\n  sudo reboot\n'
