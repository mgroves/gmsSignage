#!/bin/bash
# GMS Signage: run as the display user. See README.md for first-time setup.
set -euo pipefail
umask 077
root="$HOME/gms-signage"
repo=mgroves/gmsSignage
die() { echo "GMS Signage: $*" >&2; exit 1; }
tag_ok() { [[ $1 =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Expected a tag such as v0.0.3"; }
[[ $EUID != 0 ]] || die "Run as the display user without sudo."

# Run only from the tty1 login hook. Restart the whole Sway session on a
# release switch. A normal Ctrl+Alt+Q still returns to the console.
if [[ ${1:-} == --run ]]; then
    export GMS_MANAGED_ROOT="$root"
    while true; do
        active=$(readlink -e "$root/current")
        bash "$active/pi.sh" || echo "GMS Signage session exited." >&2
        [[ $(readlink -e "$root/current") != "$active" ]] || break
    done
    exit 0
fi

# Manage only our exact tty1 block. Keep other login commands untouched.
configure_startup() {
    /usr/bin/python3 - "$root" "$@" <<'PY'
import os, re, shutil, sys, tempfile
from pathlib import Path

root = Path(sys.argv[1])
action = sys.argv[2]
home = root.parent
profile = next((p for p in (home/'.bash_profile', home/'.bash_login') if p.is_file()),
               home/'.profile')
if profile.is_symlink():
    sys.exit('Login profile is a symlink. Review it manually.')
old = profile.read_bytes() if profile.exists() else b''
start, end = b'# BEGIN GMS SIGNAGE', b'# END GMS SIGNAGE'
hook = b'''# BEGIN GMS SIGNAGE
if [ "$(tty)" = /dev/tty1 ] && [ ! -e "$HOME/.stop-gms-signage" ]; then
    bash "$HOME/gms-signage/update.sh" --run
fi
# END GMS SIGNAGE
'''
# Recognize both managed startup and the pre-updater pi.sh command.
pattern = re.escape(hook.rstrip(b'\n')).replace(
    re.escape(b'bash "$HOME/gms-signage/update.sh" --run'),
    rb'(?:bash [^\n]+/pi\.sh|bash "\$HOME/gms-signage/update\.sh" --run)')
match = re.search(rb'(?m)^'+pattern+rb'(?:\n|$)', old)
if start in old or end in old:
    if old.count(start)!=1 or old.count(end)!=1 or not match:
        sys.exit('Unexpected startup block. Profile left unchanged.')
enable = action != '--disable-autostart'
if match:
    new = old[:match.start()] + (hook if enable else b'') + old[match.end():]
elif enable:
    new = old + (b'\n' if old and not old.endswith(b'\n') else b'') + hook
else:
    new = old
if action == 'init':
    stage = Path(sys.argv[3])
    if profile.exists():
        shutil.copy2(profile, stage/'login-profile.backup')
    os.rename(stage, root)
if new != old:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
            tmp = Path(f.name)
            f.write(new)
        if profile.exists():
            shutil.copymode(profile, tmp)
        os.replace(tmp, profile)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
if action == '--enable-autostart':
    (home/'.stop-gms-signage').unlink(missing_ok=True)
PY
}

usage='Usage: bash update.sh [--init RELEASE_DIRECTORY | --check | vX.Y.Z | --rollback | --enable-autostart | --disable-autostart]'
case ${1:-} in
    --init) [[ $# == 2 ]] || die "$usage" ;;
    --help|-h) echo "$usage"; exit ;;
    --check|--rollback|--enable-autostart|--disable-autostart|'') [[ $# -le 1 ]] || die "$usage" ;;
    *) [[ $# == 1 ]] || die "$usage"; tag_ok "$1" ;;
esac
if [[ ${1:-} == --init ]]; then
    src=$(realpath -e "$2")
    [[ -f "$src/.env" && -f "$src/VERSION" ]] || die "Expected an installed release with .env and VERSION."
    version=$(cat "$src/VERSION")
    tag_ok "$version"
    [[ ! -e "$root" && ! -L "$root" ]] || die "$root already exists. Move it aside only if it is unrelated."
    stage=$(mktemp -d "$HOME/.gms-init.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    dest="$stage/releases/$version"
    mkdir -p "$dest"
    for file in VERSION .env.example install.sh pi.sh run-player.sh sway.conf \
        player.py playlist.py snapshots.py LICENSE README.md template.csv; do
        cp -- "$src/$file" "$dest/"
    done
    install -m 600 "$src/.env" "$stage/.env"
    ln -s ../../.env "$dest/.env"
    ln -s "releases/$version" "$stage/current"
    install -m 700 "$0" "$stage/update.sh"
    configure_startup init "$stage"
    echo "Configured $version. Enable console auto-login if needed and reboot once."
    exit 0
fi

[[ -f "$root/current/VERSION" && -f "$root/.env" ]] || die "Run --init first. $usage"
cd "$root"
exec 9>.update.lock
flock -n 9 || die 'Another update is running.'
current=$(cat current/VERSION)
tag_ok "$current"
[[ $(readlink current) == "releases/$current" ]] || die 'Inconsistent current link.'
echo "Current: $current"
case ${1:-} in
    --enable-autostart|--disable-autostart)
        configure_startup "$1"
        status=disabled
        if [[ $1 == --enable-autostart ]]; then status=enabled; fi
        echo "Autostart $status for the next console login. Current playback is unchanged."
        exit 0 ;;
    --rollback)
        [[ -f previous/VERSION ]] || die "No previous version yet."
        target=$(cat previous/VERSION)
        tag_ok "$target"
        [[ $(readlink previous) == "releases/$target" ]] || die 'Inconsistent rollback link.' ;;
    --check|'')
        target=$(wget -qO- --timeout=25 --tries=2 "https://api.github.com/repos/$repo/releases/latest" |
            /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])') ||
            die 'Could not read latest GitHub release.'
        tag_ok "$target"
        echo "Latest:  $target"
        if [[ ${1:-} == --check ]]; then exit 0; fi
        if [[ $(printf '%s\n' "$current" "$target" | sort -V | tail -1) == "$current" ]]; then
            echo "No newer release."; exit 0
        fi ;;
    *) target=$1 ;;
esac
if [[ "$current" == "$target" ]]; then echo "Already selected."; exit 0; fi
stage=$(mktemp -d "$root/.update.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
dest="releases/$target"
if [[ ! -d $dest ]]; then
    [[ ${1:-} != --rollback ]] || die 'Rollback files missing.'
    package="gms-signage-$target"
    archive="$package.tar.gz"
    base="https://github.com/$repo/releases/download/$target"
    echo "Downloading $target"
    (
        cd "$stage"
        wget -q --timeout=45 --tries=2 "$base/$archive" "$base/$archive.sha256" ||
            die "Download failed for $target (wget status $?). Check connectivity and release assets."
        read -r hash name < "$archive.sha256"
        [[ $name == "$archive" && $hash =~ ^[a-f0-9]{64}$ ]] || die 'Invalid checksum file.'
        printf '%s  %s\n' "$hash" "$archive" | sha256sum -c -
        tar --no-same-owner -xzf "$archive"
        [[ $(cat "$package/VERSION") == "$target" ]] || die 'Archive version mismatch.'
        ln -s "$root/.env" "$package/.env"
    )
    candidate="$stage/$package"
else
    candidate="$dest"
fi
[[ $(cat "$candidate/VERSION") == "$target" && "$candidate/.env" -ef .env ]] || die 'Invalid local release.'
for f in install.sh pi.sh run-player.sh; do bash -n "$candidate/$f"; done
[[ -s "$candidate/sway.conf" ]] || die 'Missing Sway configuration.'
/usr/bin/python3 -m py_compile "$candidate"/{player,playlist,snapshots}.py
if [[ "$candidate" != "$dest" ]]; then
    if ! cmp -s current/install.sh "$candidate/install.sh"; then
        bash "$candidate/install.sh" pi
    fi
    mv -T "$candidate" "$dest"
fi
# Replace each link in one rename on the same filesystem.
ln -s "releases/$current" "$stage/previous"
ln -s "$dest" "$stage/current"
mv -Tf "$stage/previous" previous
mv -Tf "$stage/current" current
echo "Selected $target. Rollback version: $current"
# The old Sway socket can close before the exit reply arrives. Look for
# the selected release's managed session before reporting a restart.
managed_sway() {
    local sock=$1 pid
    pid=${sock%.sock}
    pid=${pid##*.}
    [[ -S $sock && $pid =~ ^[0-9]+$ ]] &&
        grep -Fzxq "GMS_MANAGED_ROOT=$root" "/proc/$pid/environ" 2>/dev/null &&
        grep -Fzxq "GMS_HOME=$root/releases/$2" "/proc/$pid/environ" 2>/dev/null
}

runtime="/run/user/$(id -u)"
old_socket=
for sock in "$runtime"/sway-ipc.*.sock; do
    if managed_sway "$sock" "$current"; then
        old_socket=$sock
        # The HDMI watcher can also have noticed the release switch.
        timeout 3s swaymsg -s "$sock" exit >/dev/null 2>&1 || :
        break
    fi
done

for ((attempt=0; attempt<16; attempt++)); do
    for sock in "$runtime"/sway-ipc.*.sock; do
        if managed_sway "$sock" "$target" &&
           timeout 1s swaymsg -s "$sock" -t get_version >/dev/null 2>&1; then
            echo "Sway is running for $target. Check the TV for playback."
            exit 0
        fi
    done
    sleep 0.5
done
if [[ -n $old_socket ]] && managed_sway "$old_socket" "$current"; then
    echo "The previous Sway session is still active. Reboot to start $target." >&2
    exit 1
fi
echo "No active Sway session confirmed for $target. Check HDMI and the launcher log:"
echo 'journalctl -b -t gms-signage -n 20 --no-pager'
