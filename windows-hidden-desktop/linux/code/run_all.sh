#!/usr/bin/env bash
# Every stage, one after another, so timings are never taken with another stage running.
cd "$(dirname "$0")"; O=${1:-/var/tmp/whd-run/out}; mkdir -p "$O"
{ date -Is; lsb_release -ds; uname -r; lscpu | grep 'Model name'; free -h | sed -n 2p; cat /sys/class/power_supply/AC/online; powerprofilesctl get; Xvfb -version 2>&1 | head -3; openbox --version | head -1; xdotool version
  gnome-shell --version; gnome-text-editor --version 2>/dev/null; gnome-calculator --version 2>/dev/null; /opt/libreoffice26.8/program/soffice --version; /var/tmp/xp-apps/chrome/opt/google/chrome/chrome --version; /var/tmp/xp-apps/code/VSCode-linux-x64/bin/code --version | head -1; nautilus --version; xterm -version; snap list firefox | tail -1; } > "$O/machine.txt" 2>&1
for s in xvfb probe leak handoff ax proxy input nowm clip extras; do
    echo "=== $s $(date +%T)"; timeout 3000 python3 run_linux.py "$O" "$s" > "$O/$s.stdout" 2>&1; echo "    exit $? $(wc -l < "$O/$s.jsonl" 2>/dev/null) rows"
    for n in 61 62 63 64 65 66 67 68 69 70 71; do ./xs stop $n 2>/dev/null; done; ./ushell stop 2>/dev/null
done
echo ALL DONE $(date +%T)
