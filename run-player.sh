#!/bin/bash
cd "$GMS_HOME" || exit 1
export GDK_BACKEND=wayland
mapfile -d "" -t args < "$GMS_ARGS_FILE"
while swaymsg -t get_version >/dev/null 2>&1; do
    /usr/bin/python3 player.py "${args[@]}" 2>&1 | systemd-cat -t gms-signage
    sleep 3
done
