#!/bin/bash
# Installs the brief's apps inside a plain ubuntu-base container. Used instead of `docker build`
# on a machine whose Docker build network passes through a proxy that answers 400 to some
# fetches. apt keeps what it fetched, so each retry only asks for what is left.
export DEBIAN_FRONTEND=noninteractive
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
printf 'Acquire::Retries "5";\nAcquire::http::Pipeline-Depth "0";\nAcquire::http::Proxy "DIRECT";\n' > /etc/apt/apt.conf.d/90retry
PKGS="xvfb openbox x11-utils x11-apps x11-xserver-utils xdotool wmctrl imagemagick xterm
 dbus dbus-x11 at-spi2-core python3-gi gir1.2-atspi-2.0 python3-xlib python3-pil python3-psutil
 gnome-calculator gnome-text-editor gnome-control-center gnome-shell mutter-common dconf-gsettings-backend
 libreoffice-calc libreoffice-gtk3 kcalc fonts-dejavu-core fonts-liberation adwaita-icon-theme
 ca-certificates xz-utils bzip2 cargo pkg-config locales procps weston"
apt-get update
ok=
for i in 1 2 3 4 5 6 7 8; do
    if apt-get install -y --no-install-recommends $PKGS; then ok=1; break; fi
    echo "=== attempt $i failed, retrying"; sleep 3
done
[ -n "$ok" ] || { echo PROVISION-FAILED; exit 1; }
for i in 1 2 3 4 5; do
    apt-get install -y --no-install-recommends /kit/pkgs/chrome.deb /kit/pkgs/code.deb && break
    sleep 3
done
tar -xJf /kit/pkgs/ff.tar.xz -C /opt
sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen && locale-gen
useradd -m -s /bin/bash rudra; mkdir -p /work /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix; chown rudra /work
which Xvfb openbox xdotool wmctrl gnome-calculator gnome-text-editor gnome-control-center gnome-shell soffice kcalc google-chrome code cargo
echo PROVISION-DONE
