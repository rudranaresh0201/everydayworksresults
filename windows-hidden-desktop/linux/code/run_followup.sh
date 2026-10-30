#!/usr/bin/env bash
# The stages added after the first pass; the stand-in's socket has the real default name.
cd "$(dirname "$0")"; O=${1:-/var/tmp/whd-run/out}; export USHELL_WL=wayland-0
for s in leak2 ax2 verify; do
    echo "=== $s $(date +%T)"; timeout 3000 python3 run_linux.py "$O" "$s" > "$O/$s.stdout" 2>&1; echo "    exit $? $(wc -l < "$O/$s.jsonl" 2>/dev/null) rows"
    for n in 62 64 73; do ./xs stop $n 2>/dev/null; done; ./ushell stop 2>/dev/null
done
echo FOLLOWUP DONE $(date +%T)
