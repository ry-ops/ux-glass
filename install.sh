#!/bin/sh
# Install ux-glass for this user only (no sudo):
#   ~/.local/bin/ux-glass                      -> this checkout's bin/ux-glass
#   ~/.local/share/applications/ux-glass.desktop   (menu entry)
# Start on login is a separate choice, in the tray menu (off by default).
#
#   ./install.sh            install
#   ./install.sh --remove   remove both (and the login entry, if set)
set -e
root=$(dirname "$(readlink -f "$0")")
bin="$HOME/.local/bin/ux-glass"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
desktop="$apps/ux-glass.desktop"
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/ux-glass.desktop"

if [ "$1" = "--remove" ]; then
    rm -f "$bin" "$desktop" "$autostart"
    echo "removed $bin, $desktop and any login entry"
    exit 0
fi

command -v uxplay >/dev/null || echo "note: uxplay isn't installed (sudo apt install uxplay)"
python3 -c "import PyQt6, dbus, gi" 2>/dev/null ||
    echo "note: needs python3-pyqt6, python3-dbus and python3-gi"

chmod +x "$root/bin/ux-glass"
mkdir -p "$(dirname "$bin")" "$apps"
ln -sfn "$root/bin/ux-glass" "$bin"
python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import services; print(services.desktop_entry(sys.argv[2]), end='')" \
    "$root/overlay" "$bin" > "$desktop"
echo "installed: $bin and $desktop"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "note: add ~/.local/bin to PATH to run ux-glass from a terminal";; esac
