#!/bin/bash
# All stages, in order, one log per stage.
cd /work/code || exit 1
O=/work/out
for s in ways a11y input pixels geometry; do
    rm -f "$O/$s.jsonl"
    python3 run_vd.py "$O" "$s" > "$O/$s.stdout" 2>&1
    echo "$s rc=$?"
done
echo chain-done
