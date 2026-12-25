#Pick a Debian Linux computer inside Docker
FROM debian:bookworm-slim
#xvfb (fake screen), x11vnc (screen sharing), x11-utils (gives us xdpyinfo)
RUN apt-get update && apt-get install -y --no-install-recommends \
      chromium fonts-liberation fonts-noto-color-emoji curl \
      xvfb x11vnc x11-utils xfwm4 dbus-x11 picom plank feh arc-theme thunar xfce4-terminal mousepad socat x11-xserver-utils\
    && rm -rf /var/lib/apt/lists/*

# NEW: folder where X keeps its socket. Must be made as root, writable by everyone.
RUN mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix
RUN useradd --create-home --shell /bin/bash agent
RUN apt-get update && apt-get install -y --no-install-recommends polybar rofi fonts-font-awesome fonts-inter tzdata \
    && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Madrid
COPY bar.ini /etc/bar.ini

COPY plank/dock.theme /usr/share/plank/themes/Default/dock.theme
COPY picom.conf /etc/picom-agent.conf
COPY wallpaper1.png /usr/share/wallpaper1.png
COPY entrypoint.sh /usr/local/bin/entrypoint.sh 
RUN chmod +x /usr/local/bin/entrypoint.sh
COPY plank/size.gschema.override /usr/share/glib-2.0/schemas/99_plank.gschema.override
RUN /usr/lib/x86_64-linux-gnu/glib-2.0/glib-compile-schemas /usr/share/glib-2.0/schemas

USER agent
RUN mkdir -p /home/agent/.config/plank/dock1
COPY plank/launchers/ /home/agent/.config/plank/dock1/launchers/
# NEW: every program in the container draws on screen :99
ENV DISPLAY=:99
EXPOSE 5900 9223
# replaces CMD ["chromium","--version"]
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]

