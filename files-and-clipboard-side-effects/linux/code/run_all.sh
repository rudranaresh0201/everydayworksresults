#!/usr/bin/env bash
# Whole Linux round, unattended, on private Xvfb displays only. Old results are archived, never deleted.
cd "$(dirname "$0")"
OUT=/var/tmp/fcs-run/out; mkdir -p $OUT/old
ts=$(date +%Y%m%d-%H%M%S); mkdir -p $OUT/old/$ts; mv $OUT/*.jsonl $OUT/old/$ts/ 2>/dev/null
/home/rudra-naresh0201/projects/habit/wt-msh/experiments/menus-and-shortcuts-without-hover/code/machine.sh > $OUT/machine.txt 2>&1
python3 run_fcs.py "$@" 2>&1 | tee $OUT/run.log
