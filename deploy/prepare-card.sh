#!/bin/bash
# Run on your computer: copies the office monitor to a Raspberry Pi SD card and
# turns on I2C. Safe to run again to update the app. No sudo needed.
#
#   bash deploy/prepare-card.sh [card-folder]     (default /Volumes/bootfs)
#
# On Windows, run it in Git Bash and give the card's drive, such as /e for E:.
# Not tested on Windows.
#
# Must run under macOS's bash 3.2.
set -eu
set -o pipefail
export COPYFILE_DISABLE=1

MIN_FREE_KB=5120

die() {
    printf 'Error: %s\n' "$1" >&2
    exit 1
}

[ $# -le 1 ] || die "Give at most one argument: the folder where the card is."
CARD="${1:-/Volumes/bootfs}"
CARD="${CARD%/}"
SOURCE="$(cd "$(dirname "$0")/.." && pwd)"
APP="$CARD/office-monitor"
PACKAGE="$APP/office_monitor"
CONFIG="$CARD/config.txt"

# --- Checks, all before anything is written ----------------------------------

[ -d "$CARD" ] || die "$CARD was not found. Put the SD card in the computer and wait for the 'bootfs' drive to appear. If it is somewhere else, add its path to the command (on Windows, /e for drive E:)."
if [ ! -f "$CONFIG" ] || [ ! -f "$CARD/cmdline.txt" ] || [ ! -d "$CARD/overlays" ]; then
    die "$CARD does not look like the boot drive of a Raspberry Pi SD card (it needs config.txt, cmdline.txt and overlays). Nothing was changed."
fi
[ -w "$CARD" ] || die "$CARD cannot be written to. Check the lock switch on the card adapter."
[ -f "$SOURCE/office_monitor/__main__.py" ] && [ -f "$SOURCE/settings.ini" ] &&
    [ -f "$SOURCE/deploy/setup.sh" ] ||
    die "The app files are missing from $SOURCE. Run this script from inside the project folder."

free_kb="$(df -Pk "$CARD" | awk 'NR == 2 { for (i = 2; i <= NF; i++) if ($i ~ /%$/) { print $(i - 1); exit } }')"
case "$free_kb" in
    '' | *[!0-9]*) die "Could not find out how much space is free on $CARD." ;;
esac
[ "$free_kb" -ge "$MIN_FREE_KB" ] ||
    die "There is not enough free space on $CARD ($free_kb KB free, $MIN_FREE_KB KB needed). Delete old exports and try again."

# --- Copy the app ------------------------------------------------------------

# Put things right after a failure or an interruption, in this run or an earlier one.
tidy() {
    if [ ! -d "$PACKAGE" ] && [ -d "$PACKAGE.old" ]; then
        mv "$PACKAGE.old" "$PACKAGE" || true
    fi
    rm -rf "$PACKAGE.new"
    rm -f "$APP/setup.sh.tmp" "$APP/settings.ini.tmp" "$CONFIG.tmp" \
        "$CONFIG.before-office-monitor.tmp"
}

finished=no
on_exit() {
    tidy
    if [ "$finished" != yes ]; then
        printf 'Stopped before finishing. Fix the problem above and run this again.\n' >&2
    fi
}

mkdir -p "$APP"
tidy
trap on_exit EXIT
trap 'exit 1' HUP INT TERM

# cat, not cp: it copies the contents only, never Mac extended attributes.
copy() {
    cat "$1" > "$2"
}

# Build the new copy beside the old one, and swap only when it is complete.
mkdir "$PACKAGE.new"
for file in "$SOURCE"/office_monitor/*.py; do
    copy "$file" "$PACKAGE.new/$(basename "$file")"
done
copy "$SOURCE/deploy/setup.sh" "$APP/setup.sh.tmp"

rm -rf "$PACKAGE.old"
if [ -d "$PACKAGE" ]; then
    mv "$PACKAGE" "$PACKAGE.old"
fi
mv "$PACKAGE.new" "$PACKAGE"
rm -rf "$PACKAGE.old"
mv -f "$APP/setup.sh.tmp" "$APP/setup.sh"

if [ -e "$APP/settings.ini" ]; then
    settings_note="Kept the settings.ini already on the card."
else
    copy "$SOURCE/settings.ini" "$APP/settings.ini.tmp"
    mv "$APP/settings.ini.tmp" "$APP/settings.ini"
    settings_note="Added settings.ini."
fi

# --- Turn on I2C -------------------------------------------------------------

# Succeeds if I2C is on for a Pi Zero. Only an "on" outside any section or under
# [all] counts; a later "off" there or under [pi0] cancels it.
i2c_is_on() {
    LC_ALL=C awk '
        BEGIN { section = "all"; on = 0 }
        {
            line = $0
            sub(/\r$/, "", line)
            sub(/^[ \t]+/, "", line)
            sub(/[ \t]+$/, "", line)
        }
        line ~ /^\[.*\]$/ { section = substr(line, 2, length(line) - 2); next }
        line ~ /^dtparam=/ {
            count = split(substr(line, 9), params, ",")
            for (i = 1; i <= count; i++) {
                value = "on"
                name = params[i]
                at = index(name, "=")
                if (at) { value = substr(name, at + 1); name = substr(name, 1, at - 1) }
                if (name != "i2c_arm" && name != "i2c") continue
                if (value == "on" || value == "true" || value == "yes" || value == "1") {
                    if (section == "all") on = 1
                } else if (section == "all" || section == "pi0" || section == "pi0w") {
                    on = 0
                }
            }
        }
        END { exit on ? 0 : 1 }
    ' "$1"
}

last_section() {
    LC_ALL=C awk '
        { line = $0; sub(/\r$/, "", line); sub(/[ \t]+$/, "", line) }
        line ~ /^[ \t]*\[.*\]$/ { sub(/^[ \t]+/, "", line); last = line }
        END { print last }
    ' "$1"
}

if i2c_is_on "$CONFIG"; then
    i2c_note="I2C was already turned on in config.txt."
else
    backup="$CONFIG.before-office-monitor"
    if [ ! -e "$backup" ]; then
        copy "$CONFIG" "$backup.tmp"
        mv "$backup.tmp" "$backup"
    fi

    eol='\n'
    if LC_ALL=C grep -q "$(printf '\r')\$" "$CONFIG"; then
        eol='\r\n'
    fi
    copy "$CONFIG" "$CONFIG.tmp"
    {
        # Finish the last line if the file does not end with a newline.
        if [ -s "$CONFIG" ] && [ "$(tail -c 1 "$CONFIG" | wc -l)" -eq 0 ]; then
            printf "$eol"
        fi
        printf "$eol"
        section="$(last_section "$CONFIG")"
        if [ -n "$section" ] && [ "$section" != "[all]" ]; then
            printf "[all]$eol"
        fi
        printf "# Added by the office monitor: turn on I2C for the temperature sensor$eol"
        # An empty dtoverlay= ends any overlay, so the next line applies to the Pi itself.
        printf "dtoverlay=$eol"
        printf "dtparam=i2c_arm=on$eol"
    } >> "$CONFIG.tmp"
    i2c_is_on "$CONFIG.tmp" || die "Could not turn on I2C. config.txt was not changed."
    mv -f "$CONFIG.tmp" "$CONFIG"
    i2c_note="Turned on I2C in config.txt (the old file is config.txt.before-office-monitor)."
fi

# --- Remove Mac clutter and finish -------------------------------------------

# Only beside our own files; the exports folder is never looked into.
rm -f "$APP/.DS_Store" "$APP"/._* "$PACKAGE/.DS_Store" "$PACKAGE"/._* \
    "$CARD/._office-monitor" "$CARD/._config.txt" "$CARD/._config.txt.before-office-monitor"
sync
finished=yes

printf 'The card is ready.\n\n'
printf '  Copied the app to %s\n' "$APP"
printf '  %s\n' "$settings_note"
printf '  %s\n\n' "$i2c_note"
if [ "$(uname -s)" = Darwin ]; then
    printf 'Next: eject the card, for example with this command:\n\n'
    printf '  diskutil eject %q\n\n' "$CARD"
else
    printf 'Next: eject the card safely.\n\n'
fi
printf 'Then put it in the Pi and start it. The first time only, open a terminal\n'
printf 'on the Pi and run:\n\n'
printf '  bash /boot/firmware/office-monitor/setup.sh\n'
