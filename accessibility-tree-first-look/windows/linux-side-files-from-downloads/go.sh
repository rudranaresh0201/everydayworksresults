#!/usr/bin/env bash
/var/tmp/ax-run/run_linux.sh /var/tmp/ax-run/out A-lx-x11 2>&1 | tee /var/tmp/ax-run/out/A-lx-x11-console.txt
echo; echo "FINISHED. Press Enter: X closes and you are back at the text login."
read -r _
