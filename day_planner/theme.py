"""Caelestia (QuickShell) theming for this app.

Reads the Material-You scheme that caelestia generates from the wallpaper
(~/.local/state/caelestia/scheme.json) and applies it as a QPalette plus an
app-specific stylesheet matching the shell's look: Google Sans Flex, rounded
(pill) buttons, tonal Material 3 surfaces. If the scheme file is missing,
nothing is applied and the platform theme (qtengine) is left in charge.

The scheme file is watched, so the app re-themes live when the wallpaper
(and thus the shell's colors) changes.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

SCHEME_PATH = Path.home() / ".local/state/caelestia/scheme.json"
SHELL_FONT_PATH = Path(
    "/etc/xdg/quickshell/caelestia/assets/google-sans-flex/"
    "GoogleSansFlex-VariableFont_GRAD,ROND,opsz,slnt,wdth,wght.ttf")
FONT_FAMILY = "Ubuntu Nerd Font"
FONT_SIZE_PT = 12.0

_font_family: str | None = None


def load_scheme() -> dict[str, QColor] | None:
    try:
        data = json.loads(SCHEME_PATH.read_text(encoding="utf-8"))
        return {k: QColor(f"#{v}") for k, v in data["colours"].items()}
    except (OSError, KeyError, ValueError):
        return None


def _app_font_family() -> str:
    """Ubuntu Nerd Font if installed, else the shell's Google Sans Flex file."""
    global _font_family
    if _font_family is None:
        if FONT_FAMILY in QFontDatabase.families():
            _font_family = FONT_FAMILY
        elif SHELL_FONT_PATH.exists():
            font_id = QFontDatabase.addApplicationFont(str(SHELL_FONT_PATH))
            families = QFontDatabase.applicationFontFamilies(font_id)
            _font_family = families[0] if families else "Sans Serif"
        else:
            _font_family = "Sans Serif"
    return _font_family


def build_palette(c: dict[str, QColor]) -> QPalette:
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, c["background"])
    p.setColor(QPalette.ColorRole.WindowText, c["onBackground"])
    p.setColor(QPalette.ColorRole.Base, c["surfaceContainerLow"])
    p.setColor(QPalette.ColorRole.AlternateBase, c["surfaceContainer"])
    p.setColor(QPalette.ColorRole.Text, c["onSurface"])
    p.setColor(QPalette.ColorRole.PlaceholderText, c["onSurfaceVariant"])
    p.setColor(QPalette.ColorRole.Button, c["surfaceContainerHigh"])
    p.setColor(QPalette.ColorRole.ButtonText, c["onSurface"])
    p.setColor(QPalette.ColorRole.Highlight, c["primary"])
    p.setColor(QPalette.ColorRole.HighlightedText, c["onPrimary"])
    p.setColor(QPalette.ColorRole.ToolTipBase, c["surfaceContainerHighest"])
    p.setColor(QPalette.ColorRole.ToolTipText, c["onSurface"])
    p.setColor(QPalette.ColorRole.Link, c["primary"])
    p.setColor(QPalette.ColorRole.LinkVisited, c["secondary"])
    # roles the timeline grid uses
    p.setColor(QPalette.ColorRole.Mid, c["outlineVariant"])
    p.setColor(QPalette.ColorRole.Dark, c["outline"])
    p.setColor(QPalette.ColorRole.Light, c["surfaceBright"])
    disabled = QColor(c["onSurfaceVariant"])
    disabled.setAlpha(120)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText,
                 QPalette.ColorRole.ButtonText, QPalette.ColorRole.PlaceholderText):
        p.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    return p


def build_stylesheet(c: dict[str, QColor]) -> str:
    def n(key: str) -> str:
        return c[key].name()

    hover = QColor(c["primary"])
    hover.setAlpha(28)  # M3 hover state layer: primary at ~11%

    return f"""
QWidget {{
    font-family: "{_app_font_family()}";
    font-size: {FONT_SIZE_PT}pt;
}}
QMainWindow, QDialog {{
    background: {n('background')};
}}
QToolBar {{
    background: {n('background')};
    border: none;
    padding: 6px;
    spacing: 6px;
}}
QToolBar::separator {{
    background: {n('outlineVariant')};
    width: 1px;
    margin: 6px 6px;
}}
QToolBar QLabel {{
    color: {n('onSurfaceVariant')};
    background: transparent;
}}
QToolButton {{
    background: {n('surfaceContainerHigh')};
    color: {n('onSurface')};
    border: none;
    border-radius: 14px;
    padding: 5px 10px;
}}
QToolButton:hover {{
    background: {n('surfaceContainerHighest')};
}}
QToolButton:pressed {{
    background: {n('surfaceVariant')};
    border-radius: 8px;
}}
QToolButton:checked {{
    background: {n('primaryContainer')};
    color: {n('onPrimaryContainer')};
}}
QToolButton:disabled {{
    background: {n('surfaceContainerLow')};
}}
QPushButton {{
    background: {n('surfaceContainerHigh')};
    color: {n('onSurface')};
    border: none;
    border-radius: 15px;
    padding: 6px 18px;
    min-height: 18px;
}}
QPushButton:hover {{
    background: {n('surfaceContainerHighest')};
}}
QPushButton:pressed {{
    background: {n('surfaceVariant')};
    border-radius: 10px;
}}
QPushButton:default {{
    background: {n('primary')};
    color: {n('onPrimary')};
}}
QPushButton:default:hover {{
    background: {n('primaryFixed')};
}}
QPushButton:disabled {{
    background: {n('surfaceContainerLow')};
}}
QComboBox, QDateEdit, QTimeEdit, QSpinBox, QLineEdit {{
    background: {n('surfaceContainerHigh')};
    color: {n('onSurface')};
    border: 1px solid {n('outlineVariant')};
    border-radius: 12px;
    padding: 4px 10px;
    selection-background-color: {n('primary')};
    selection-color: {n('onPrimary')};
}}
/* the 22px drop-down arrow sits inside the right padding box; give the
   center-aligned toolbar fields the same amount on the left so their text
   is centered in the visible pill */
QComboBox#templateCombo, QComboBox#incrementCombo, QDateEdit#dateNav {{
    padding-left: 32px;
}}
QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus, QLineEdit:focus {{
    border: 1px solid {n('primary')};
}}
QComboBox:hover, QDateEdit:hover, QTimeEdit:hover {{
    background: {n('surfaceContainerHighest')};
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    border: none;
    width: 22px;
}}
QTimeEdit::up-button, QTimeEdit::down-button,
QSpinBox::up-button, QSpinBox::down-button,
QDateEdit::up-button, QDateEdit::down-button {{
    border: none;
    background: transparent;
    width: 18px;
}}
QComboBox QLineEdit {{
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}}
QComboBox QAbstractItemView {{
    background: {n('surfaceContainerHigh')};
    color: {n('onSurface')};
    border: 1px solid {n('outlineVariant')};
    border-radius: 10px;
    padding: 4px;
    selection-background-color: {n('primaryContainer')};
    selection-color: {n('onPrimaryContainer')};
}}
QMenu {{
    background: {n('surfaceContainerHigh')};
    color: {n('onSurface')};
    border: 1px solid {n('outlineVariant')};
    border-radius: 10px;
    padding: 5px;
}}
QMenu::item {{
    border-radius: 7px;
    padding: 5px 14px;
}}
QMenu::item:selected {{
    background: {n('primaryContainer')};
    color: {n('onPrimaryContainer')};
}}
QMenu::separator {{
    height: 1px;
    background: {n('outlineVariant')};
    margin: 4px 8px;
}}
QListWidget {{
    background: {n('surfaceContainerLow')};
    border: 1px solid {n('outlineVariant')};
    border-radius: 12px;
    padding: 4px;
}}
QListWidget::item {{
    border-radius: 8px;
    padding: 4px 6px;
}}
QListWidget::item:selected {{
    background: {n('primaryContainer')};
    color: {n('onPrimaryContainer')};
}}
QListWidget::item:hover:!selected {{
    background: {hover.name(QColor.NameFormat.HexArgb)};
}}
QGraphicsView {{
    background: {n('surfaceContainerLow')};
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {n('outlineVariant')};
    border-radius: 3px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{
    background: {n('outline')};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QStatusBar {{
    background: {n('background')};
    color: {n('onSurfaceVariant')};
}}
QToolTip {{
    background: {n('surfaceContainerHighest')};
    color: {n('onSurface')};
    border: 1px solid {n('outlineVariant')};
    padding: 4px 8px;
}}
QCalendarWidget QWidget {{
    alternate-background-color: {n('surfaceContainer')};
}}
QCalendarWidget QAbstractItemView {{
    background: {n('surfaceContainerHigh')};
    selection-background-color: {n('primaryContainer')};
    selection-color: {n('onPrimaryContainer')};
}}
"""


def apply_theme(app: QApplication) -> bool:
    """Apply the caelestia scheme. Returns False if no scheme is available."""
    scheme = load_scheme()
    if scheme is None:
        return False
    font = QFont()
    font.setFamilies([_app_font_family(), "Sans Serif"])
    font.setPointSizeF(FONT_SIZE_PT)
    app.setFont(font)
    app.setPalette(build_palette(scheme))
    app.setStyleSheet(build_stylesheet(scheme))
    return True


class ThemeWatcher(QObject):
    """Re-applies the theme when caelestia regenerates the scheme file."""

    theme_changed = Signal()

    def __init__(self, app: QApplication, parent=None):
        super().__init__(parent)
        self._app = app
        self._watcher = QFileSystemWatcher(self)
        # the file is replaced atomically, so watch the directory as well
        # and re-arm the file watch after every change
        if SCHEME_PATH.parent.exists():
            self._watcher.addPath(str(SCHEME_PATH.parent))
        if SCHEME_PATH.exists():
            self._watcher.addPath(str(SCHEME_PATH))
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self._reapply)
        self._watcher.fileChanged.connect(lambda _: self._debounce.start())
        self._watcher.directoryChanged.connect(lambda _: self._debounce.start())

    def _reapply(self) -> None:
        if (str(SCHEME_PATH) not in self._watcher.files()) and SCHEME_PATH.exists():
            self._watcher.addPath(str(SCHEME_PATH))
        if apply_theme(self._app):
            self.theme_changed.emit()
