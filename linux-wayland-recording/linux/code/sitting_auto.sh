#!/bin/bash
# The hands-off part, on the real session. Every step stops by itself if the person touches the machine.
# Usage: sitting_auto.sh OUTDIR [steps...]. Each step's exit code goes to OUTDIR/rc.txt.
cd "$(dirname "$0")"; export WLR_WORK=67,32,1469,832; O=$1; shift; mkdir -p "$O"
step() { n=$1; shift; "$@" >"$O/$n.out" 2>&1 </dev/null; echo "$n rc=$?" >>"$O/rc.txt"; }
F=--force-renderer-accessibility
for s in "${@:-machine getroot editor writer firefox chrome vscode chrome0 vscode0 files fillc fillf gtk4 gtk3 qt qtf gtk3x cfox cchrome clip}"; do for t in $s; do case $t in
  wsdown) python3 -c "import sys;sys.path.insert(0,'.');import wl,time;d=wl.Driver();d.press('super','pgdn');time.sleep(1);d.stop()" 2>/dev/null;;
  wsup) python3 -c "import sys;sys.path.insert(0,'.');import wl,time;d=wl.Driver();d.press('super','pgup');time.sleep(1);d.stop()" 2>/dev/null;;
  machine) { date; lsb_release -ds; uname -r; gnome-shell --version; echo "session=$XDG_SESSION_TYPE desktop=$XDG_CURRENT_DESKTOP"; lscpu | grep 'Model name'; free -h | sed -n 2p; echo "AC online: $(cat /sys/class/power_supply/AC*/online)"; powerprofilesctl get; python3 -c "import sys;sys.path.insert(0,'.');import wl;print('monitor',wl.monitor(),'scale',wl.scale(),'logical',wl.logical())"; snap list firefox | tail -1; /var/tmp/xp-apps/chrome/opt/google/chrome/chrome --version; grep -m1 '"version"' /var/tmp/xp-apps/code/VSCode-linux-x64/resources/app/package.json; /opt/libreoffice26.8/program/soffice --version; gnome-text-editor --version; } >"$O/machine.txt" 2>&1;;
  getroot) step getroot python3 -u getroot.py 51;;
  fresh) python3 prep_firefox.py >/dev/null; rm -rf /var/tmp/wlr-run/home;;
  editor|writer|firefox) step $t env WLR_SETTLE=$([ $t = writer ] && echo 7 || ([ $t = firefox ] && echo 9 || echo 3)) python3 -u run.py $t "$O/m" ${WLR_REPS:-3};;
  chrome|vscode) step $t env WLR_FLAGS=$F WLR_SETTLE=8 python3 -u run.py $t "$O/m" ${WLR_REPS:-3};;
  chrome0) step chrome0 env WLR_SETTLE=8 python3 -u run.py chrome "$O/noflag" 1;;
  vscode0) step vscode0 env WLR_SETTLE=9 python3 -u run.py vscode "$O/noflag" 1;;
  files) step files python3 -u extras.py files "$O/x";;
  fillc) step fillc env WLR_FLAGS=$F python3 -u extras.py fill "$O/x" chrome;;
  ffresh) python3 prep_firefox.py >/dev/null;;
  fillf) step fillf python3 -u extras.py fill "$O/x" firefox;;
  gtk4|gtk3|qt|qtf|gtk3x) step c-$t timeout 90 python3 -u extras.py coords "$O/x" $t;;
  cfox) step c-firefox timeout 120 python3 -u extras.py coords "$O/x" firefox;;
  cchrome) step c-chrome timeout 90 env WLR_FLAGS=$F python3 -u extras.py coords "$O/x" chrome;;
  clip) step clip timeout 90 python3 -u extras.py clip "$O/x";;
esac; done; done
echo finished >>"$O/rc.txt"
