"""MainWindow: toolbar, day/template mode orchestration, persistence.

This is the only module that talks to storage. The scene just shows
`self.current_entries` and reports edits via signals.
"""

from __future__ import annotations

import datetime

from PySide6.QtCore import QDate, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateEdit,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from day_planner import APP_NAME, storage
from day_planner.dialogs import (
    CategoryManagerDialog,
    EntryDialog,
    PreferencesDialog,
    TemplateManagerDialog,
)
from day_planner.models import DayOverride, DayTemplate, Entry, Settings, new_id
from day_planner.timeline import TimelineScene, TimelineView

INCREMENTS = [("15 min", 15), ("30 min", 30), ("1 h", 60), ("1:30 h", 90)]


class _ComboClickFilter(QObject):
    """Opens the popup when the (read-only) text area of a combo is clicked."""

    def __init__(self, combo: QComboBox):
        super().__init__(combo)
        self._combo = combo

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and self._combo.isEnabled():
            self._combo.showPopup()
            return True
        return False


def _center_combo(combo: QComboBox) -> None:
    """Center the displayed text of a combo box (Qt has no direct API for this)."""
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    le = combo.lineEdit()
    le.setReadOnly(True)
    le.setAlignment(Qt.AlignmentFlag.AlignCenter)
    le.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    le.installEventFilter(_ComboClickFilter(combo))


def _center_combo_items(combo: QComboBox) -> None:
    for i in range(combo.count()):
        combo.setItemData(i, Qt.AlignmentFlag.AlignCenter,
                          Qt.ItemDataRole.TextAlignmentRole)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.categories = storage.load_categories()
        self.templates = storage.load_templates(self.categories)

        self.mode: str = "day"  # "day" | "template"
        self.current_date: datetime.date = datetime.date.today()
        self.current_template_id: str = self._valid_template_id(
            self.settings.last_template_id)
        self.current_entries: list[Entry] = []
        self.day_is_override: bool = False
        self._syncing = False

        self.scene = TimelineScene(self)
        self.view = TimelineView(self.scene)
        self.scene.entries_edited.connect(self._persist)
        self.scene.edit_requested.connect(self._edit_entry)
        self.scene.duplicate_requested.connect(self._duplicate_entry)
        self.scene.delete_requested.connect(self._delete_entry)
        self.scene.create_requested.connect(self._create_entry)

        self.banner = QLabel()
        self.banner.setAutoFillBackground(True)
        self.banner.setMargin(6)
        self._apply_banner_palette()
        self.banner.hide()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.banner)
        layout.addWidget(self.view)
        self.setCentralWidget(central)

        self._build_toolbar()
        self._build_shortcuts()

        self.status_label = QLabel()
        self.statusBar().addWidget(self.status_label)

        geo = self.settings.window_geometry
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1100, 900)

        self._apply_scene_config()
        self._load_day(animate=False)
        self.view.setFocus()
        if self.current_date == datetime.date.today():
            now = datetime.datetime.now()
            QTimer.singleShot(0, lambda: self.view.scroll_to_minute(
                now.hour * 60 + now.minute))

    # -- UI construction -------------------------------------------------------

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)

        def spacer() -> QWidget:
            w = QWidget()
            w.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Preferred)
            return w

        tb.addWidget(spacer())

        self.act_prev = QAction("◀", self)
        self.act_prev.setToolTip("Previous day (Left)")
        self.act_prev.triggered.connect(lambda: self._shift_date(-1))
        tb.addAction(self.act_prev)

        self.date_edit = QDateEdit(QDate(self.current_date))
        self.date_edit.setObjectName("dateNav")
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("ddd dd.MM.yyyy")
        self.date_edit.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.date_edit.dateChanged.connect(self._on_date_changed)
        tb.addWidget(self.date_edit)

        self.act_next = QAction("▶", self)
        self.act_next.setToolTip("Next day (Right)")
        self.act_next.triggered.connect(lambda: self._shift_date(1))
        tb.addAction(self.act_next)

        self.act_today = QAction("Today", self)
        self.act_today.setToolTip("Jump to today (T)")
        self.act_today.triggered.connect(
            lambda: self.date_edit.setDate(QDate(datetime.date.today())))
        tb.addAction(self.act_today)

        tb.addSeparator()
        self.template_combo = QComboBox()
        self.template_combo.setObjectName("templateCombo")
        self.template_combo.setToolTip("Day template")
        _center_combo(self.template_combo)
        self._rebuild_template_combo()
        self.template_combo.currentIndexChanged.connect(self._on_template_changed)
        tb.addWidget(self.template_combo)

        self.act_edit_template = QAction("Edit template", self)
        self.act_edit_template.setCheckable(True)
        self.act_edit_template.setToolTip(
            "Toggle between adjusting this day and editing the template itself")
        self.act_edit_template.toggled.connect(self._on_mode_toggled)
        tb.addAction(self.act_edit_template)

        tb.addSeparator()
        self.increment_combo = QComboBox()
        self.increment_combo.setObjectName("incrementCombo")
        self.increment_combo.setToolTip("Grid increment (snapping and time labels)")
        _center_combo(self.increment_combo)
        for label, minutes in INCREMENTS:
            self.increment_combo.addItem(label, minutes)
        _center_combo_items(self.increment_combo)
        idx = self.increment_combo.findData(self.settings.increment)
        self.increment_combo.setCurrentIndex(idx if idx >= 0 else 1)
        self.increment_combo.currentIndexChanged.connect(self._on_increment_changed)
        tb.addWidget(self.increment_combo)

        tb.addSeparator()
        self.act_new = QAction("＋ New", self)
        self.act_new.setToolTip("New entry (Ctrl+N)")
        self.act_new.setShortcut(QKeySequence("Ctrl+N"))
        self.act_new.triggered.connect(self._new_entry)
        tb.addAction(self.act_new)

        self.act_reset = QAction("Reset", self)
        self.act_reset.setToolTip("Discard this day's adjustments and return to the template")
        self.act_reset.triggered.connect(self._reset_day)
        tb.addAction(self.act_reset)

        tb.addSeparator()
        menu = QMenu(self)
        menu.addAction("Categories…", self._manage_categories)
        menu.addAction("Templates…", self._manage_templates)
        menu.addSeparator()
        menu.addAction("Preferences…", self._preferences)
        more = QToolButton()
        more.setText("⋮")
        more.setMenu(menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        tb.addWidget(more)

        tb.addWidget(spacer())

    def _build_shortcuts(self) -> None:
        def view_shortcut(key, slot):
            sc = QShortcut(QKeySequence(key), self.view)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(slot)

        view_shortcut(Qt.Key.Key_Left, lambda: self._shift_date(-1))
        view_shortcut(Qt.Key.Key_Right, lambda: self._shift_date(1))
        view_shortcut(Qt.Key.Key_T,
                      lambda: self.date_edit.setDate(QDate(datetime.date.today())))
        view_shortcut(Qt.Key.Key_Delete, self._delete_selected)
        # window-wide alternatives that never collide with widget editing
        QShortcut(QKeySequence("Alt+Left"), self,
                  activated=lambda: self._shift_date(-1))
        QShortcut(QKeySequence("Alt+Right"), self,
                  activated=lambda: self._shift_date(1))

    # -- helpers ------------------------------------------------------------------

    def _valid_template_id(self, tid: str) -> str:
        if any(t.id == tid for t in self.templates):
            return tid
        return self.templates[0].id

    def _current_template(self) -> DayTemplate:
        tid = self._valid_template_id(self.current_template_id)
        self.current_template_id = tid
        return next(t for t in self.templates if t.id == tid)

    def _default_category_id(self) -> str:
        return self.categories[0].id if self.categories else ""

    def _apply_scene_config(self) -> None:
        self.scene.set_config(
            self.settings.day_start, self.settings.day_end,
            self.settings.increment, self.categories)

    def _rebuild_template_combo(self) -> None:
        self._syncing = True
        try:
            self.template_combo.clear()
            for t in self.templates:
                self.template_combo.addItem(t.name, t.id)
            _center_combo_items(self.template_combo)
            idx = self.template_combo.findData(self.current_template_id)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)
        finally:
            self._syncing = False

    def _sync_template_combo(self) -> None:
        self._syncing = True
        try:
            idx = self.template_combo.findData(self.current_template_id)
            if idx >= 0:
                self.template_combo.setCurrentIndex(idx)
        finally:
            self._syncing = False

    # -- day / template loading --------------------------------------------------

    def _load_day(self, animate: bool = True) -> None:
        override = storage.load_day(self.current_date)
        if override is not None:
            self.day_is_override = True
            if any(t.id == override.template_id for t in self.templates):
                self.current_template_id = override.template_id
            self.current_entries = override.entries
        else:
            self.day_is_override = False
            self.current_entries = self._current_template().copy_entries()
        self.scene.set_entries(self.current_entries, animate=animate)
        self._sync_template_combo()
        self._refresh_ui()

    def _enter_template_mode(self, animate: bool = True) -> None:
        tpl = self._current_template()
        self.current_entries = tpl.entries  # alias: edits hit the template directly
        self.scene.set_entries(self.current_entries, animate=animate)
        self._refresh_ui()

    def _refresh_ui(self) -> None:
        in_day = self.mode == "day"
        for w in (self.act_prev, self.act_next, self.act_today, self.date_edit):
            w.setEnabled(in_day)
        if in_day:
            self.banner.hide()
            self.act_reset.setEnabled(storage.day_has_override(self.current_date))
            if self.day_is_override:
                self.status_label.setText("Adjusted day — differs from its template")
            else:
                self.status_label.setText("Following template")
            self.setWindowTitle(
                f"{self.current_date.strftime('%a %d.%m.%Y')} — {APP_NAME}")
        else:
            tpl = self._current_template()
            self.banner.setText(
                f"Editing template “{tpl.name}” — changes apply to every day using it")
            self.banner.show()
            self.act_reset.setEnabled(False)
            self.status_label.setText("Template mode")
            self.setWindowTitle(f"Template: {tpl.name} — {APP_NAME}")

    # -- persistence -----------------------------------------------------------------

    def _persist(self) -> None:
        if self.mode == "template":
            storage.save_templates(self.templates)
        else:
            self.day_is_override = True
            storage.save_day(DayOverride(
                date=self.current_date.isoformat(),
                template_id=self.current_template_id,
                entries=self.current_entries,
            ))
        self._refresh_ui()

    # -- toolbar slots -----------------------------------------------------------------

    def _shift_date(self, days: int) -> None:
        if self.mode == "day":
            self.date_edit.setDate(QDate(self.current_date + datetime.timedelta(days=days)))

    def _on_date_changed(self, qdate: QDate) -> None:
        if self._syncing:
            return
        self.current_date = qdate.toPython()
        self._load_day(animate=True)

    def _on_template_changed(self, idx: int) -> None:
        if self._syncing or idx < 0:
            return
        tid = self.template_combo.itemData(idx)
        if self.mode == "template":
            self.current_template_id = tid
            self.settings.last_template_id = tid
            self._enter_template_mode(animate=True)
            return
        if storage.day_has_override(self.current_date):
            answer = QMessageBox.question(
                self, "Discard adjustments?",
                "This day has its own adjustments. Switching the template "
                "discards them. Continue?")
            if answer != QMessageBox.StandardButton.Yes:
                self._sync_template_combo()
                return
            storage.delete_day(self.current_date)
        self.current_template_id = tid
        self.settings.last_template_id = tid
        self._load_day(animate=True)

    def _on_mode_toggled(self, checked: bool) -> None:
        self.mode = "template" if checked else "day"
        if checked:
            self._enter_template_mode(animate=True)
        else:
            self._load_day(animate=True)

    def _on_increment_changed(self, idx: int) -> None:
        self.settings.increment = self.increment_combo.itemData(idx)
        self._apply_scene_config()

    def _reset_day(self) -> None:
        if self.mode != "day" or not storage.day_has_override(self.current_date):
            return
        answer = QMessageBox.question(
            self, "Reset day",
            "Discard this day's adjustments and return to the template?")
        if answer == QMessageBox.StandardButton.Yes:
            storage.delete_day(self.current_date)
            self._load_day(animate=True)

    # -- entry CRUD ------------------------------------------------------------------------

    def _find_entry(self, entry_id: str) -> Entry | None:
        return next((e for e in self.current_entries if e.id == entry_id), None)

    def _new_entry(self) -> None:
        start = self.settings.day_start
        if self.mode == "day" and self.current_date == datetime.date.today():
            now = datetime.datetime.now()
            m = self.scene.snap_floor(now.hour * 60 + now.minute)
            if self.scene.range_min <= m < self.scene.range_max:
                start = m
        end = min(start + 60, self.scene.range_max)
        self._create_entry(start, max(end, start + self.settings.increment))

    def _create_entry(self, start: int, end: int) -> None:
        entry = Entry(id=new_id(), title="New entry",
                      category_id=self._default_category_id(),
                      start_min=start, end_min=end)
        dlg = EntryDialog(entry, self.categories, self)
        if dlg.exec():
            self.current_entries.append(entry)
            self.scene.set_entries(self.current_entries, animate=True)
            self._persist()

    def _edit_entry(self, entry_id: str) -> None:
        entry = self._find_entry(entry_id)
        if entry is None:
            return
        dlg = EntryDialog(entry, self.categories, self)
        if dlg.exec():
            self.scene.set_entries(self.current_entries, animate=True)
            self._persist()

    def _duplicate_entry(self, entry_id: str) -> None:
        entry = self._find_entry(entry_id)
        if entry is None:
            return
        copy = entry.copy(new_ids=True)
        copy.title = f"{entry.title} (copy)"
        self.current_entries.insert(self.current_entries.index(entry) + 1, copy)
        self.scene.set_entries(self.current_entries, animate=True)
        self._persist()

    def _delete_entry(self, entry_id: str) -> None:
        entry = self._find_entry(entry_id)
        if entry is None:
            return
        self.current_entries.remove(entry)
        self.scene.set_entries(self.current_entries, animate=True)
        self._persist()

    def _delete_selected(self) -> None:
        ids = self.scene.selected_entry_ids()
        if not ids:
            return
        self.current_entries = [e for e in self.current_entries if e.id not in ids]
        if self.mode == "template":
            tpl = self._current_template()
            tpl.entries = self.current_entries
        self.scene.set_entries(self.current_entries, animate=True)
        self._persist()

    # -- managers / preferences -------------------------------------------------------------

    def _category_usage(self, cat_id: str) -> int:
        n = sum(1 for t in self.templates for e in t.entries if e.category_id == cat_id)
        n += sum(1 for e in self.current_entries if e.category_id == cat_id)
        return n

    def _manage_categories(self) -> None:
        dlg = CategoryManagerDialog(self.categories, self._category_usage, self)
        dlg.exec()
        storage.save_categories(self.categories)
        self._apply_scene_config()

    def _manage_templates(self) -> None:
        dlg = TemplateManagerDialog(self.templates, self)
        dlg.exec()
        storage.save_templates(self.templates)
        self.current_template_id = self._valid_template_id(self.current_template_id)
        self._rebuild_template_combo()
        if self.mode == "template":
            self._enter_template_mode(animate=True)
        else:
            self._load_day(animate=True)

    def _preferences(self) -> None:
        dlg = PreferencesDialog(self.settings.day_start, self.settings.day_end, self)
        if dlg.exec():
            start, end = dlg.day_range()
            self.settings.day_start = start
            self.settings.day_end = end
            self._apply_scene_config()

    # -- theming ---------------------------------------------------------------------------------

    def _apply_banner_palette(self) -> None:
        pal = QApplication.palette()
        banner_pal = self.banner.palette()
        banner_pal.setColor(QPalette.ColorRole.Window,
                            pal.color(QPalette.ColorRole.Highlight))
        banner_pal.setColor(QPalette.ColorRole.WindowText,
                            pal.color(QPalette.ColorRole.HighlightedText))
        self.banner.setPalette(banner_pal)

    def refresh_theme(self) -> None:
        """Called when the caelestia scheme changes on disk."""
        self._apply_banner_palette()
        self.scene.update()
        for item in self.scene.items():
            item.update()

    # -- lifecycle -------------------------------------------------------------------------------

    def closeEvent(self, event) -> None:
        self.settings.window_geometry = self.saveGeometry()
        super().closeEvent(event)
