#!/bin/bash
# Removes what this experiment left on the machine. Raw runs in /var/tmp/wlr-run stay until findings are written.
rm -rf ~/snap/firefox/common/wlr-profile ~/.local/share/applications/com.everydayhabit.HabitTest.desktop
rm -f ~/wlr-portal.sh
