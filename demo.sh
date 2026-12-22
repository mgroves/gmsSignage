#!/bin/sh
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 -m http.server 8787 --bind 127.0.0.1 --directory demo &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
sleep 0.4
kill -0 "$server"
/usr/bin/python3 player.py --windowed --csv demo.csv "$@"
