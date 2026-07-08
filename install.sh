#!/usr/bin/env bash
# Installs a desktop entry + icon so Day Planner shows up in the app launcher.
# Run from anywhere after cloning; re-run after moving the repo.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA_HOME/applications"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"

if ! python3 -c "import PySide6" 2>/dev/null; then
    echo "warning: PySide6 not found for $(command -v python3)." >&2
    echo "         Install it first (e.g. 'sudo pacman -S pyside6' or 'pip install PySide6')." >&2
fi

mkdir -p "$APP_DIR" "$ICON_DIR"
cp "$REPO_DIR/assets/day-planner.svg" "$ICON_DIR/day-planner.svg"

cat > "$APP_DIR/day-planner.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Day Planner
GenericName=Day Planner
Comment=Timetable-style day planner with reusable day templates
Exec=env PYTHONPATH=$REPO_DIR python3 -m day_planner
Path=$REPO_DIR
Icon=day-planner
Terminal=false
Categories=Office;Calendar;Qt;
Keywords=planner;schedule;timetable;routine;template;
StartupWMClass=day-planner
EOF

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APP_DIR" || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q "$DATA_HOME/icons/hicolor" || true

echo "Installed:"
echo "  $APP_DIR/day-planner.desktop"
echo "  $ICON_DIR/day-planner.svg"
echo "'Day Planner' should now appear in your app launcher."
