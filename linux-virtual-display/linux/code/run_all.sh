#!/usr/bin/env bash
# Every stage, one after another, so timings are never taken with another stage running.
cd "$(dirname "$0")"; O=${1:-/var/tmp/lvd-run/out}; mkdir -p "$O"
export USHELL_WL=wayland-0 LVD_LIBS=/var/tmp/lvd-libs/root/usr/lib/x86_64-linux-gnu
./cleanup.sh
{ date -Is; lsb_release -ds; uname -r; lscpu | grep 'Model name'; free -h | sed -n 2p; echo "AC online: $(cat /sys/class/power_supply/AC/online)"; powerprofilesctl get; openbox --version | head -1; xdotool version
  gnome-shell --version; gnome-calculator --version 2>/dev/null; gnome-control-center --version 2>/dev/null; /opt/libreoffice26.8/program/soffice --version; /var/tmp/xp-apps/chrome/opt/google/chrome/chrome --version 2>/dev/null; /var/tmp/xp-apps/code/VSCode-linux-x64/bin/code --version | head -1; PYTHONPATH=/var/tmp/lvd-qt python3 -c 'import PySide6;print("PySide6",PySide6.__version__)'; snap list firefox | tail -1; } > "$O/machine.txt" 2>&1
for s in display leak times ax input wm overlap geometry; do
    echo "=== $s $(date +%T)"; timeout 3000 python3 run_lvd.py "$O" "$s" > "$O/$s.stdout" 2>&1; echo "    exit $? $(wc -l < "$O/$s.jsonl" 2>/dev/null) rows"
    ./cleanup.sh
done
echo ALL DONE $(date +%T)
