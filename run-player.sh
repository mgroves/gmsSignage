#!/bin/bash
cd "$GMS_HOME" || exit 1
export GDK_BACKEND=wayland
mapfile -d "" -t args < "$GMS_ARGS_FILE"
while swaymsg -t get_version >/dev/null 2>&1; do
    start=$SECONDS
    PYTHONFAULTHANDLER=1 /usr/bin/python3 player.py "${args[@]}" 2>&1 | systemd-cat -t gms-signage
    status=${PIPESTATUS[0]}
    signal=""
    if (( status > 128 )); then
        name=$(kill -l "$status" 2>/dev/null) && signal=" (possible SIG$name)"
    fi
    printf 'Player exited with status %d%s after %ds. Retrying in 3s if Sway is running.\n' \
        "$status" "$signal" "$((SECONDS-start))" | systemd-cat -t gms-signage
    sleep 3
done
