#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ $EUID == 0 ]]; then echo 'Run as the player user, without sudo.'; exit 1; fi
profile="$HOME/.profile"
for f in "$HOME/.bash_profile" "$HOME/.bash_login"; do
    if [[ -f "$f" ]]; then profile="$f"; break; fi
done
if [[ ${1:-} == remove ]]; then
    sed -i '/^# BEGIN GMS SIGNAGE$/,/^# END GMS SIGNAGE$/d' "$profile"
    echo "Removed startup block from $profile"
    exit
fi
if ! grep -qs '^# BEGIN GMS SIGNAGE$' "$profile"; then
    {
        printf '\n# BEGIN GMS SIGNAGE\n'
        printf 'if [ "$(tty)" = /dev/tty1 ] && [ ! -e "$HOME/.stop-gms-signage" ]; then\n'
        printf '    bash %q\n' "$PWD/pi.sh"
        printf 'fi\n# END GMS SIGNAGE\n'
    } >> "$profile"
fi
echo "Startup enabled on tty1 via $profile. Enable console auto-login in raspi-config."
