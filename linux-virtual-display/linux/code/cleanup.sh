#!/usr/bin/env bash
# Everything this experiment may have left running. Nothing else on this machine uses Xvfb.
cd "$(dirname "$0")"
./ushell stop 2>/dev/null; ./xs stop 80 2>/dev/null
pkill -x Xvfb 2>/dev/null
pkill -u "$USER" -f '[k]eeper\.py' 2>/dev/null
sleep 1
