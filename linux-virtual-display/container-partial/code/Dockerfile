# linux-virtual-display: a container with the brief's apps. It runs Xvfb and every app on the
# same userland the brief targets, but there is no login session and no real desktop in it.
# Findings from it say so.
FROM ubuntu-base-local:26.04
ENV DEBIAN_FRONTEND=noninteractive
RUN printf 'Acquire::Retries "8";\nAcquire::http::Pipeline-Depth "0";\nAcquire::http::No-Cache "true";\n' > /etc/apt/apt.conf.d/90retry
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb openbox x11-utils x11-apps x11-xserver-utils xdotool wmctrl imagemagick xterm \
    dbus dbus-x11 at-spi2-core python3-gi gir1.2-atspi-2.0 python3-xlib python3-pil python3-psutil \
    gnome-calculator gnome-text-editor gnome-control-center gnome-shell mutter-common dconf-gsettings-backend \
    libreoffice-calc libreoffice-gtk3 kcalc fonts-dejavu-core fonts-liberation adwaita-icon-theme \
    wget ca-certificates xz-utils bzip2 cargo pkg-config locales procps \
 && sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen && locale-gen
COPY pkgs/chrome.deb pkgs/code.deb pkgs/ff.tar.xz /tmp/
RUN apt-get install -y --no-install-recommends /tmp/chrome.deb /tmp/code.deb && tar -xJf /tmp/ff.tar.xz -C /opt && rm -f /tmp/chrome.deb /tmp/code.deb /tmp/ff.tar.xz
RUN useradd -m -s /bin/bash rudra && mkdir -p /work /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix && chown rudra /work
USER rudra
ENV USER=rudra LANG=en_US.UTF-8
WORKDIR /work
