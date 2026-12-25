#!/bin/bash
set -e
: "${VNC_PASSWORD:?VNC_PASSWORD is not set. Pass it with -e VNC_PASSWORD=...}"
rm -f /tmp/.X99-lock
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp &
for i in $(seq 1 50); do
    if xdpyinfo -display :99 >/dev/null 2>&1; then break; fi
    sleep 0.1
done
xdpyinfo -display :99 >/dev/null 2>&1 || { echo "Xvfb never came up"; exit 1; }
echo "screen :99 is ready"
eval "$(dbus-launch --sh-syntax)"
xfconf-query -c xfwm4 -p /general/theme -n -t string -s Arc-Dark
xfwm4 --compositor=off &
picom --backend xrender --config /etc/picom-agent.conf &
feh --bg-fill /usr/share/wallpaper1.png
xrandr --setmonitor dock 1920/508x1068/286+0+0 screen
for i in $(seq 1 50); do
    if xprop -root _NET_SUPPORTED | grep -q _NET_ACTIVE_WINDOW; then break; fi
    sleep 0.1
done
polybar --config=/etc/bar.ini top &
plank &
x11vnc -display :99 -forever -shared -rfbport 5900 -passwd "$VNC_PASSWORD" -quiet &
socat TCP-LISTEN:9223,fork,reuseaddr TCP:127.0.0.1:9222 &
exec chromium --no-sandbox --no-first-run --remote-debugging-port=9222 --window-size=1280,800 --window-position=100,100 https://www.wikipedia.org