import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from day_planner import APP_NAME, ORG_NAME


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(ORG_NAME)
    app.setApplicationDisplayName(APP_NAME)
    # match the desktop entry so Wayland associates the window with the launcher icon
    app.setDesktopFileName("day-planner")
    icon_path = Path(__file__).resolve().parent.parent / "assets" / "day-planner.svg"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    from day_planner.main_window import MainWindow
    from day_planner.theme import ThemeWatcher, apply_theme

    apply_theme(app)
    win = MainWindow()
    watcher = ThemeWatcher(app, parent=app)
    watcher.theme_changed.connect(win.refresh_theme)
    win.show()
    return app.exec()
