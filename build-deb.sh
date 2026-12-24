#!/bin/sh
set -eu
cd "$(dirname "$0")"
version=$(cat VERSION)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/usr/share/bluetooth-login" "$root/usr/bin" "$root/usr/share/applications"
cat > "$root/DEBIAN/control" <<EOF
Package: bluetooth-login
Version: $version
Section: utils
Priority: optional
Architecture: all
Maintainer: Bluetooth Login contributors
Depends: python3 (>= 3.11), python3-dbus, python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, bluez, systemd
Description: Bluetooth presence diagnostics and optional screen locking
 User-controlled desktop utility; does not modify system authentication.
EOF
for f in bluetooth_login.py beacon_probe.py bluetooth_login_gui.py README.md icon.svg VERSION; do
    install -m644 "$f" "$root/usr/share/bluetooth-login/$f"
done
cat > "$root/usr/bin/bluetooth-login" <<'EOF'
#!/bin/sh
exec /usr/bin/python3 /usr/share/bluetooth-login/bluetooth_login_gui.py "$@"
EOF
chmod 755 "$root/usr/bin/bluetooth-login"
cat > "$root/usr/share/applications/bluetooth-login.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Bluetooth Login
Exec=/usr/bin/bluetooth-login
Icon=/usr/share/bluetooth-login/icon.svg
Terminal=false
Categories=Utility;
EOF
mkdir -p dist
dpkg-deb --root-owner-group --build "$root" "dist/bluetooth-login_${version}_all.deb"

