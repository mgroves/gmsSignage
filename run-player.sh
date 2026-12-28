#!/bin/bash
cd "$GMS_HOME" || exit 1
export GDK_BACKEND=wayland
mapfile -d "" -t args < "$GMS_ARGS_FILE"
while swaymsg -t get_version >/dev/null 2>&1; do
    start=$SECONDS
    PYTHONFAULTHANDLER=1 /usr/bin/python3 player.py "${args[@]}" 2>&1 | systemd-cat -t gms-signage
    status=${PIPESTATUS[0]}
    # The display connection closes during a planned Sway shutdown.
    if [[ -n ${GMS_MANAGED_ROOT:-} && -d "$GMS_MANAGED_ROOT/current" &&
          ! "$GMS_MANAGED_ROOT/current" -ef "$GMS_HOME" ]]; then
        reason="release switch"
    elif [[ -e "$GMS_SESSION_DIR/quit" ]]; then
        reason="keyboard exit"
    elif [[ -e "$GMS_SESSION_DIR/stop-${SWAYSOCK##*/}" ]]; then
        reason="HDMI change"
    elif ! swaymsg -t get_version >/dev/null 2>&1; then
        reason="display session ended (player status $status)"
    else
        reason=""
    fi
    if [[ -n $reason ]]; then
        printf 'Player stopped after %ds: %s.\n' "$((SECONDS-start))" "$reason" |
            systemd-cat -t gms-signage
        # If the shutdown request failed, keep supervising the player.
        sleep 3
        continue
    fi
    signal=""
    if (( status > 128 )); then
        name=$(kill -l "$status" 2>/dev/null) && signal=" (possible SIG$name)"
    fi
    printf 'Player exited with status %d%s after %ds. Retrying in 3s if Sway is running.\n' \
        "$status" "$signal" "$((SECONDS-start))" | systemd-cat -t gms-signage
    sleep 3
done
