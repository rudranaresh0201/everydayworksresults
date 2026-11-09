#!/usr/bin/env bash
# Follow-ups after the main run, about 25 minutes. Private displays only.
cd "$(dirname "$0")"; P=/usr/bin/python3; L=/var/tmp/cwm-run/more.log
{
$P run_followup.py wayland spacing
$P run_followup.py x11 deferred
$P run_followup.py wayland deferred
CWM_TESTS=calc-press $P run_cwm.py wayland matrix front
mkdir -p /var/tmp/cwm-run/out/first-try; mv /var/tmp/cwm-run/out/x11-vscode.jsonl /var/tmp/cwm-run/out/first-try/ 2>/dev/null
$P run_cwm.py x11 vscode
mv /var/tmp/cwm-run/out/x11-tricky.jsonl /var/tmp/cwm-run/out/wayland-tricky.jsonl /var/tmp/cwm-run/out/first-try/ 2>/dev/null
$P run_cwm.py x11 tricky
$P run_cwm.py wayland tricky
echo ALLDONE
} >> "$L" 2>&1
