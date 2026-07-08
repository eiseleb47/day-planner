# Day Planner

A timetable-style day planner built with PySide6 (Qt Widgets).

Theming: the app reads the Material-You scheme that caelestia (QuickShell)
generates from the wallpaper (`~/.local/state/caelestia/scheme.json`), loads the
shell's Google Sans Flex font, and styles all widgets to match the overlay
(tonal surfaces, pill buttons, rounded inputs). The scheme file is watched, so
the app re-themes live when the wallpaper changes. If the file is absent, it
falls back to the system Qt platform theme (qtengine).

The core idea: you define reusable **day templates** (routines). Each calendar day
shows its template — and when you drag entries around, only that day changes.
The template stays untouched and the next day starts fresh.

## Install

Requires Python 3 with PySide6 (`sudo pacman -S pyside6` on Arch,
or `pip install PySide6`).

```sh
git clone https://github.com/eiseleb47/day-planner.git
cd day-planner
./install.sh   # adds a launcher entry + icon for the current user
```

`install.sh` writes `~/.local/share/applications/day-planner.desktop` pointing at
the cloned repo, so "Day Planner" appears in your app launcher. Re-run it if you
move the repo; delete that file (and the icon it mentions) to uninstall.

## Run

```sh
python -m day_planner   # from the repo root, or use the launcher entry
```

## Usage

- **Drag an entry's body** to move it (duration preserved), **drag its top/bottom edge**
  to resize, **hold Shift while dragging** to ripple-shift all later entries along with it.
- Everything snaps to the grid increment (toolbar: 15 min / 30 min / 1 h / 1:30 h).
  Times are stored in minutes, so changing the grid never alters your data.
- **Drag on empty timeline space** (or `Ctrl+N`) to create an entry; **double-click** to edit;
  right-click for duplicate/delete; `Del` deletes the selection.
- **Edit template** (toolbar toggle) switches to editing the template itself —
  a banner reminds you that these changes apply to every day using it.
- **Reset day** discards a day's adjustments and returns it to the template.
- Navigate days with ◀ ▶ / the date picker / `Left`/`Right`/`T` (timeline focused)
  or `Alt+Left`/`Alt+Right`.
- **Categories…** manages activity types and their colors; **Templates…** manages
  templates (create/rename/duplicate/delete).

## Data

Human-readable JSON in `~/.local/share/day_planner/`:

- `categories.json` — activity types and colors
- `templates.json` — all day templates
- `days/<date>.json` — one file per adjusted day (deleting one = reset to template)

Settings (grid increment, day range, window geometry) live in
`~/.config/day_planner/day_planner.conf`.
