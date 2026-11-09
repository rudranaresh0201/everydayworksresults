#!/usr/bin/env bash
# Whole Linux round, unattended, on private Xvfb displays only. Old results are archived, never deleted.
cd "$(dirname "$0")"
OUT=/var/tmp/msh-run/out; mkdir -p $OUT/old
[ -f $OUT/trials.jsonl ] && mv $OUT/trials.jsonl $OUT/old/trials-$(date +%Y%m%d-%H%M%S).jsonl
./machine.sh > $OUT/machine.txt 2>&1
python3 run_msh.py "$@" 2>&1 | tee $OUT/run.log
