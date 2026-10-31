#!/bin/bash
# Stand-in trial of every app, one rep. Debug only: real numbers come from the login session.
cd "$(dirname "$0")"; O=/var/tmp/wlr-run/s3; mkdir -p $O
for a in ${1:-editor writer chrome vscode}; do
  F=""; [ $a = chrome -o $a = vscode ] && F=--force-renderer-accessibility
  S=3; [ $a = writer ] && S=6; [ $a = vscode ] && S=8; [ $a = chrome ] && S=5
  timeout 170 ./ushell run env WLR_STANDIN=1 WLR_FLAGS=$F WLR_SETTLE=$S python3 -u run.py $a $O 1 >$O/$a.out 2>&1 </dev/null; echo "$a rc=$?" >>$O/rc.txt
done
echo done >>$O/rc.txt
