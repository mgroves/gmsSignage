#!/bin/bash
set -eu
cd "$(dirname "$0")"
export GMS_HOME="$PWD"
export WLR_LIBINPUT_NO_DEVICES=1
# Hand arguments to the player without putting the spreadsheet URL into a shell command.
export GMS_ARGS_FILE="$(mktemp)"
trap 'rm -f "$GMS_ARGS_FILE"' EXIT
if (( $# )); then printf '%s\0' "$@" > "$GMS_ARGS_FILE"; fi
setterm --blank 0 --powerdown 0 2>/dev/null || true
dbus-run-session -- sway -c "$GMS_HOME/sway.conf"
