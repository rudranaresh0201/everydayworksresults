#!/usr/bin/env bash
# Everything that needs nobody at the machine. About 45 minutes. Private displays only.
cd "$(dirname "$0")"; P=/usr/bin/python3; L=/var/tmp/cwm-run/run.log; mkdir -p /var/tmp/cwm-run/out
{ date; for f in /sys/class/power_supply/*/uevent; do grep -hE 'POWER_SUPPLY_(ONLINE|STATUS|CAPACITY)=' "$f"; done; lsb_release -ds; uname -r; lscpu | grep 'Model name'; free -h | sed -n 2p; gnome-calculator --version; gnome-text-editor --version; /var/tmp/xp-apps/chrome/opt/google/chrome/chrome --version; grep -m1 "\"version\"" /var/tmp/xp-apps/code/VSCode-linux-x64/resources/app/package.json; gnome-shell --version; gsettings get org.gnome.desktop.interface toolkit-accessibility; } > /var/tmp/cwm-run/machine.txt 2>&1
{
$P run_cwm.py x11 matrix front behind minimised long-minimised other-desktop
$P run_cwm.py x11 speed
$P run_cwm.py x11 tricky
$P run_cwm.py x11 vscode
$P run_cwm.py wayland matrix front behind minimised long-minimised other-desktop locked long-locked display-off locked+off
$P run_cwm.py wayland speed
$P run_cwm.py wayland tricky
CWM_OPEN_OFF=1 CWM_REPS=3 $P run_cwm.py wayland matrix opened-locked+off
echo ALLDONE
} >> "$L" 2>&1
