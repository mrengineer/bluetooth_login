#!/bin/sh
# User-local installer. Does not change PAM, start a monitor, or require sudo.
set -eu
from=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
base="$HOME/.local/share/bluetooth-login"
bin="$HOME/.local/bin/bluetooth-login"
desktop="$HOME/.local/share/applications/bluetooth-login.desktop"
python3 -c 'import dbus, gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' || { echo 'Install missing Ubuntu dependencies: python3-dbus python3-gi gir1.2-gtk-4.0 gir1.2-adw-1' >&2; exit 1; }
if [ -e "$base" ] && [ ! -f "$base/.bluetooth-login-owned" ]; then echo 'Existing unrelated install directory; refusing to overwrite.' >&2; exit 1; fi
if [ -e "$bin" ] && ! grep -q '# bluetooth-login user launcher' "$bin"; then echo 'Existing unrelated launcher; refusing to overwrite.' >&2; exit 1; fi
if [ -e "$desktop" ] && ! grep -q '^X-Bluetooth-Login-Owned=true$' "$desktop"; then echo 'Existing unrelated desktop entry; refusing to overwrite.' >&2; exit 1; fi
mkdir -p "$base" "$(dirname "$bin")" "$(dirname "$desktop")"
for file in bluetooth_login.py beacon_probe.py bluetooth_login_gui.py README.md icon.svg VERSION; do install -m 644 "$from/$file" "$base/$file"; done
printf '%s\n' 'bluetooth-login' > "$base/.bluetooth-login-owned"
cat > "$bin" <<'LAUNCH'
#!/bin/sh
# bluetooth-login user launcher
exec python3 "$HOME/.local/share/bluetooth-login/bluetooth_login_gui.py" "$@"
LAUNCH
chmod 755 "$bin"
cat > "$desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Bluetooth Login
Comment=Bluetooth presence diagnostics and optional screen lock
Exec=$bin
Icon=$base/icon.svg
Terminal=false
Categories=Utility;
X-Bluetooth-Login-Owned=true
DESKTOP
printf 'Installed: %s\nOpen Bluetooth Login from the applications menu. Nothing is activated automatically.\n' "$bin"
