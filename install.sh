#!/bin/bash
set -eu
cd "$(dirname "$0")"
extra=()
case ${1:-} in
    pi) extra=(sway dbus-daemon) ;;
    wsl) ;;
    *) echo 'Usage: bash install.sh pi   OR   bash install.sh wsl'; exit 2 ;;
esac
sudo apt-get update
sudo apt-get install -y --no-install-recommends python3 python3-gi python3-gi-cairo \
    gir1.2-gtk-3.0 gir1.2-webkit2-4.1 glib-networking ca-certificates tzdata \
    fonts-dejavu-core fonts-noto-color-emoji "${extra[@]}"
if [[ ! -e .env ]]; then cp .env.example .env; fi