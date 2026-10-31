#!/bin/bash
# Task 6. portal_round.sh OUTDIR LABEL. first = three dialogs for the person to answer, then token reruns. later = token reruns only (after login or reboot).
cd "$(dirname "$0")"; O=$1; L=$2; mkdir -p "$O"; J=$O/portal.jsonl; ID=com.everydayhabit.HabitTest
shot() { sleep 3; python3 -c "import sys;sys.path.insert(0,'.');import wl;d=wl.Driver();wl.frame(d.node,'$O/$1.png');d.stop()" 2>/dev/null; }
bare() { python3 -u portal.py "$J" "$1" "$O/token-bare" "${@:2}"; }
reg() { python3 -u portal.py "$J" "$1" "$O/token-reg" --register $ID "${@:2}"; }
scope() { systemd-run --user --scope --quiet --unit=app-$ID-$$-$RANDOM.scope python3 -u portal.py "$J" "$1" "$O/token-scope" "${@:2}"; }
if [ "$L" = first ]; then
  shot dialog-bare & bare first-bare; wait
  shot dialog-registered & reg first-registered; wait
  shot dialog-scope & scope first-scope; wait
fi
for m in bare reg scope; do $m "$L-$m-token" --use-token --timeout 25 --secs 12; done
