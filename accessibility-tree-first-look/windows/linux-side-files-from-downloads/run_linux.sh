#!/usr/bin/env bash
# Task 4 on Linux: measure the standard app set, 1 warm-up + 10 snapshots each.
#
#   ./run_linux.sh <out_dir> <label>        e.g.  ./run_linux.sh /tmp/ax-run/out A-lx-x11
#
# Run it as habit-test, inside the session being measured (X11: an xterm in
# Openbox; Wayland: a terminal in GNOME). It needs, next to itself:
#   dumper                    the release build of code/dumper
#   fixtures/                 output of make_fixtures.py (sheet, editor lines, Documents)
# and habit-test's ~/Documents filled from fixtures/Documents.
#
# It refuses to run on battery. Each app is started in the brief's state,
# read, then closed, so no app's tree is measured with another app's load.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$1"; LABEL="$2"
DUMPER="$HERE/dumper"; FX="$HERE/fixtures"
SNAPSHOTS=11   # snapshot 0 is the warm-up
mkdir -p "$OUT"

# --- 0. preconditions --------------------------------------------------------
ac=$(cat /sys/class/power_supply/AC*/online 2>/dev/null | head -1)
[ "$ac" = "1" ] || { echo "On battery: plug in and run again."; exit 1; }
[ "$(whoami)" = "habit-test" ] || { echo "Run this as habit-test (only its trees go into data/)."; exit 1; }
(cd "$FX" && sha256sum -c --quiet SHA256SUMS) || { echo "fixtures do not match SHA256SUMS"; exit 1; }
# Fill ~/Documents from the fixtures if it is missing or empty; never touch one that has other content.
if [ ! -d ~/Documents ] || [ -z "$(ls -A ~/Documents)" ]; then
    mkdir -p ~/Documents && cp -r "$FX/Documents/." ~/Documents/
fi
[ "$(ls ~/Documents | wc -l)" = "15" ] || { echo "~/Documents should hold exactly the 15 fixture items"; exit 1; }

# Under startx the systemd/D-Bus user services do not know the X display;
# without this, apps started by D-Bus activation (and the a11y bus) cannot open windows.
if [ -n "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then
    export XDG_SESSION_TYPE=x11
    systemctl --user import-environment DISPLAY XAUTHORITY 2>/dev/null
    dbus-update-activation-environment --systemd DISPLAY XAUTHORITY 2>/dev/null
fi
gsettings set org.gnome.desktop.interface toolkit-accessibility true

# --- 1. the machine ----------------------------------------------------------
{
    echo "label: $LABEL"; date -Is
    lsb_release -ds; uname -r
    echo "session: ${XDG_SESSION_TYPE:-?} desktop: ${XDG_CURRENT_DESKTOP:-none} wm: $(wmctrl -m 2>/dev/null | head -1)"
    lscpu | grep -E "Model name|^CPU\(s\)"
    free -m | head -2
    echo "power: AC=$ac profile=$(powerprofilesctl get 2>/dev/null)"
    command -v xrandr >/dev/null && [ -n "${DISPLAY:-}" ] && xrandr 2>/dev/null | grep -E "\*|connected primary"
    echo "scaling: $(gsettings get org.gnome.desktop.interface text-scaling-factor) text, $(gsettings get org.gnome.desktop.interface scaling-factor) ui"
    echo "libreoffice: $(libreoffice26.8 --version 2>/dev/null)"
    echo "gtk4: $(dpkg-query -W -f '${Version}' libgtk-4-1 2>/dev/null)  at-spi2-core: $(dpkg-query -W -f '${Version}' at-spi2-core 2>/dev/null)"
    echo "dumper: $(sha256sum "$DUMPER" | cut -c1-16)"
} > "$OUT/$LABEL-machine.txt" 2>&1
cat "$OUT/$LABEL-machine.txt"

# --- 2. the standard app set -------------------------------------------------
# Open writable copies: a file the user cannot write opens "read-only", which
# changes LibreOffice's window (info bar, disabled tools) away from the brief's state.
WORK=~/ax-work; rm -rf "$WORK"; mkdir -p "$WORK"
cp "$FX/sheet-1000x10.ods" "$FX/editor-lines.txt" "$WORK/"

# LibreOffice shows "Tip of the Day" on a user's first start; switch it off in the
# profile before the first launch so the sheet window is what gets measured.
LO_PROFILE=~/.config/libreoffice/4/user
if [ ! -f "$LO_PROFILE/registrymodifications.xcu" ]; then
    mkdir -p "$LO_PROFILE"
    cat > "$LO_PROFILE/registrymodifications.xcu" <<'XCU'
<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Setup/Product"><prop oor:name="ooSetupLastVersion" oor:op="fuse"><value>26.8</value></prop></item>
</oor:items>
XCU
fi

# short name | name on the AT-SPI bus | window title contains | process to close | command that opens the brief's state
APPS=(
    "calc|gnome-calculator|Calculator|gnome-calculator|gnome-calculator --mode=basic"
    "editor|gnome-text-editor|Text Editor|gnome-text-editor|gnome-text-editor --standalone $WORK/editor-lines.txt"
    "files|nautilus|Documents|nautilus|nautilus --new-window $HOME/Documents"
    "settings|gnome-control-center|Settings|gnome-control-center|env XDG_CURRENT_DESKTOP=GNOME gnome-control-center display"
    "sheet|soffice|LibreOffice Calc|soffice.bin|libreoffice26.8 --calc --norestore $WORK/sheet-1000x10.ods"
)

# Match the full command line: process names are cut at 15 characters
# ("gnome-calculato"), so pkill -x would silently miss and the old window
# (in its old state) would be measured.
close_app() { pkill -u "$USER" -f "(^|/)$1( |\$)" 2>/dev/null; sleep 2; }

for entry in "${APPS[@]}"; do
    IFS='|' read -r short bus title proc cmd <<< "$entry"
    echo; echo "=== $short: $cmd"
    close_app "$proc"
    pgrep -u "$USER" -f "(^|/)$proc( |\$)" >/dev/null && { echo "$short: could not close the running copy; skipped" | tee -a "$OUT/$LABEL-skipped.txt"; continue; }
    $cmd >/dev/null 2>&1 &

    # Wait until the window is on the accessibility bus (up to 60 s), then let it settle.
    found=0
    for _ in $(seq 60); do
        if "$DUMPER" --app "$bus" --title "$title" --wait 0 --snapshots 0 >/dev/null 2>&1; then found=1; break; fi
        sleep 1
    done
    [ $found = 1 ] || { echo "$short: window never appeared on the AT-SPI bus; skipped" | tee -a "$OUT/$LABEL-skipped.txt"; continue; }
    sleep 5

    "$DUMPER" --app "$bus" --title "$title" --wait 0 --snapshots $SNAPSHOTS --label "$LABEL-$short" --out "$OUT"
    close_app "$proc"
done

echo; echo "done: $(ls "$OUT" | wc -l) files in $OUT"
