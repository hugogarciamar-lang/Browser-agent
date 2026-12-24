#!/bin/bash
set -e
: "${VNC_PASSWORD:?VNC_PASSWORD is not set. Pass it with -e VNC_PASSWORD=...}"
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
plank &
x11vnc -display :99 -forever -shared -rfbport 5900 -passwd "$VNC_PASSWORD" -quiet &
exec chromium --no-sandbox --no-first-run --window-size=1280,800 --window-position=100,100 https://www.wikipedia.org