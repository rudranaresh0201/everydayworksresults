#!/usr/bin/env bash
# Machine record (GETTING-STARTED Part 4): OS, kernel, CPU, RAM, power, app and toolkit versions.
echo "date: $(date -Is)"; lsb_release -ds; uname -r
grep -m1 'model name' /proc/cpuinfo; free -h | sed -n 2p
echo "power: $(cat /sys/class/power_supply/AC*/online 2>/dev/null | sed 's/1/plugged in/;s/0/on battery/') profile=$(powerprofilesctl get 2>/dev/null)"
echo "session under test: private Xvfb 1920x1080x24 @96 dpi + Openbox $(openbox --version | head -1 | awk '{print $2}'), own D-Bus + AT-SPI bus"
echo "libatspi: $(dpkg-query -W -f='${Version}' libatspi2.0-0t64 2>/dev/null || dpkg-query -W -f='${Version}' libatspi2.0-0)"
echo "at-spi2-core: $(dpkg-query -W -f='${Version}' at-spi2-core)"
echo "GTK3: $(dpkg-query -W -f='${Version}' libgtk-3-0t64 2>/dev/null)  GTK4: $(dpkg-query -W -f='${Version}' libgtk-4-1 2>/dev/null)"
echo "Qt (PySide6): $(PYTHONPATH=/var/tmp/lvd-qt python3 -c 'import PySide6;print(PySide6.__version__)')"
echo "GNOME Text Editor: $(gnome-text-editor --version 2>/dev/null | head -1)"; echo "Nautilus: $(nautilus --version 2>/dev/null)"
echo "GNOME Settings: $(gnome-control-center --version 2>/dev/null | tail -1)"
echo "LibreOffice: $(/opt/libreoffice26.8/program/soffice --version 2>/dev/null)"
echo "Chrome: $(/var/tmp/xp-apps/chrome/opt/google/chrome/chrome --version 2>/dev/null)"
echo "VS Code: $(/var/tmp/xp-apps/code/VSCode-linux-x64/bin/code --version 2>/dev/null | head -1)"
echo "Python: $(python3 --version)  PyGObject: $(python3 -c 'import gi;print(gi.__version__)')"
