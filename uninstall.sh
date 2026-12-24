#!/bin/sh
set -eu
base="$HOME/.local/share/bluetooth-login"
bin="$HOME/.local/bin/bluetooth-login"
desktop="$HOME/.local/share/applications/bluetooth-login.desktop"
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/bluetooth-login.desktop"
if [ -f "$autostart" ] && [ ! -L "$autostart" ] && grep -q '^X-Bluetooth-Login-Owned=true$' "$autostart"; then rm -- "$autostart"; fi
if [ -f "$bin" ] && grep -q '# bluetooth-login user launcher' "$bin"; then rm -- "$bin"; fi
if [ -f "$desktop" ] && grep -q '^X-Bluetooth-Login-Owned=true$' "$desktop"; then rm -- "$desktop"; fi
if [ -f "$base/.bluetooth-login-owned" ]; then
    for file in bluetooth_login.py beacon_probe.py bluetooth_login_gui.py README.md icon.svg VERSION .bluetooth-login-owned; do rm -f -- "$base/$file"; done
    rmdir "$base" 2>/dev/null || true
fi
printf 'Bluetooth Login launcher removed. Ubuntu authentication was not changed.\n'
