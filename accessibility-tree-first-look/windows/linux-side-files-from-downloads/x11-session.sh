#!/bin/sh
# X11 sitting: Openbox as window manager, one xterm running the measurement.
# When the xterm closes, this script ends and X shuts down by itself.
openbox &
sleep 2
xterm -geometry 150x45 -e /var/tmp/ax-run/go.sh
