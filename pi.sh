#!/bin/bash
set -eu

# Raspberry Pi 5, one TV on either HDMI port. Card numbers can change.
hdmi_output() {
    local file status
    for file in /sys/class/drm/card*-HDMI-A-*/status; do
        [[ -r "$file" ]] || continue
        read -r status < "$file" || continue
        if [[ $status == connected ]]; then
            printf '%s\n' "$file"
            return
        fi
    done
    return 0
}

# Return control to update.sh --run when a release changes, even without a TV.
release_changed() {
    [[ -n ${GMS_MANAGED_ROOT:-} && -d "$GMS_MANAGED_ROOT/current" &&
       ! "$GMS_MANAGED_ROOT/current" -ef "$GMS_HOME" ]]
}

log() {
    logger -t gms-signage -- "$*" || printf '%s\n' "$*" >&2
}

# Sway supplies its own IPC socket to this child. Never exit another session.
if [[ ${1:-} == --watch-hdmi ]]; then
    while [[ -S "$SWAYSOCK" && -d "$GMS_SESSION_DIR" ]]; do
        if release_changed; then
            reason="Release changed"
        elif [[ $(hdmi_output) != "$GMS_HDMI" ]]; then
            reason="HDMI disconnected or switched"
        else
            sleep 2
            continue
        fi
        log "$reason. Ending this display session."
        touch "$GMS_SESSION_DIR/stop-${SWAYSOCK##*/}"
        if swaymsg -s "$SWAYSOCK" exit >/dev/null 2>&1 || [[ ! -S $SWAYSOCK ]]; then
            exit 0
        fi
        rm -f "$GMS_SESSION_DIR/stop-${SWAYSOCK##*/}"
        log "Sway did not confirm shutdown. Rechecking HDMI."
        sleep 2
    done
    exit 0
fi

cd "$(dirname "$0")"
export GMS_HOME="$PWD"
export WLR_LIBINPUT_NO_DEVICES=1
GMS_SESSION_DIR=$(mktemp -d)
export GMS_SESSION_DIR
export GMS_ARGS_FILE="$GMS_SESSION_DIR/args"
trap 'rm -rf -- "$GMS_SESSION_DIR"' EXIT
# Preserve arguments across reconnects without shell interpolation.
: > "$GMS_ARGS_FILE"
if (( $# )); then printf '%s\0' "$@" > "$GMS_ARGS_FILE"; fi
setterm --blank 0 --powerdown 0 2>/dev/null || true

while ! release_changed; do
    GMS_HDMI=$(hdmi_output)
    if [[ -z $GMS_HDMI ]]; then
        log "Waiting for an HDMI display."
        until [[ -n $GMS_HDMI ]]; do
            sleep 2
            if release_changed; then exit 0; fi
            GMS_HDMI=$(hdmi_output)
        done
    fi
    export GMS_HDMI
    log "HDMI connected ($GMS_HDMI). Starting Sway."
    status=0
    dbus-run-session -- sway -c "$GMS_HOME/sway.conf" || status=$?
    # A deliberate Ctrl+Alt+Q exits to the console, even with HDMI connected.
    if [[ -e "$GMS_SESSION_DIR/quit" ]]; then
        log "Playback stopped from the keyboard."
        exit 0
    elif release_changed; then
        log "Switching to the selected release."
        exit 0
    fi
    log "Display session ended (Sway status $status). Rechecking HDMI in 3s."
    sleep 3
done
