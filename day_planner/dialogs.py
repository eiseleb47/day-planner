"""Dialogs: entry editor, category manager, template manager, preferences."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QTime, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
)

from day_planner.models import Category, DayTemplate, Entry, new_id


def _time_to_min(t: QTime, *, end_of_day: bool = False) -> int:
    m = t.hour() * 60 + t.minute()
    # A 00:00 end time means "end of day" (24:00)
    if end_of_day and m == 0:
        return 24 * 60
    return m


def _min_to_time(m: int) -> QTime:
    return QTime((m // 60) % 24, m % 60)


def _swatch(color: str) -> QIcon:
    pm = QPixmap(14, 14)
    pm.fill(QColor(color))
    return QIcon(pm)


class EntryDialog(QDialog):
    """Edits an Entry in place on accept."""

    def __init__(self, entry: Entry, categories: list[Category], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Entry")
        self._entry = entry

        self.title_edit = QLineEdit(entry.title)
        self.category_combo = QComboBox()
        for c in categories:
            self.category_combo.addItem(_swatch(c.color), c.name, c.id)
        idx = self.category_combo.findData(entry.category_id)
        if idx >= 0:
            self.category_combo.setCurrentIndex(idx)

        self.start_edit = QTimeEdit(_min_to_time(entry.start_min))
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit(_min_to_time(entry.end_min))
        self.end_edit.setDisplayFormat("HH:mm")

        form = QFormLayout()
        form.addRow("Title:", self.title_edit)
        form.addRow("Category:", self.category_combo)
        form.addRow("Start:", self.start_edit)
        form.addRow("End:", self.end_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._try_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    def _try_accept(self) -> None:
        start = _time_to_min(self.start_edit.time())
        end = _time_to_min(self.end_edit.time(), end_of_day=True)
        if end <= start:
            QMessageBox.warning(self, "Invalid times", "End time must be after start time.")
            return
        self._entry.title = self.title_edit.text().strip() or "Untitled"
        self._entry.category_id = self.category_combo.currentData() or self._entry.category_id
        self._entry.start_min = start
        self._entry.end_min = end
        self.accept()


class CategoryManagerDialog(QDialog):
    """Edits the categories list in place. Caller saves afterwards."""

    def __init__(self, categories: list[Category],
                 usage_count: Callable[[str], int], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Categories")
        self._categories = categories
        self._usage_count = usage_count

        self.list = QListWidget()
        self._reload()

        btn_add = QPushButton("Add…")
        btn_rename = QPushButton("Rename…")
        btn_color = QPushButton("Color…")
        btn_delete = QPushButton("Delete")
        btn_add.clicked.connect(self._add)
        btn_rename.clicked.connect(self._rename)
        btn_color.clicked.connect(self._color)
        btn_delete.clicked.connect(self._delete)
        self.list.itemDoubleClicked.connect(lambda _: self._color())

        side = QVBoxLayout()
        for b in (btn_add, btn_rename, btn_color, btn_delete):
            side.addWidget(b)
        side.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.clicked.connect(self.accept)

        top = QHBoxLayout()
        top.addWidget(self.list, 1)
        top.addLayout(side)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)

    def _reload(self) -> None:
        self.list.clear()
        for c in self._categories:
            item = QListWidgetItem(_swatch(c.color), c.name)
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.list.addItem(item)

    def _current(self) -> Category | None:
        item = self.list.currentItem()
        if item is None:
            return None
        cid = item.data(Qt.ItemDataRole.UserRole)
        return next((c for c in self._categories if c.id == cid), None)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(self, "New category", "Name:")
        if not ok or not name.strip():
            return
        color = QColorDialog.getColor(QColor("#4a90d9"), self, "Category color")
        if not color.isValid():
            return
        self._categories.append(Category(id=new_id(), name=name.strip(), color=color.name()))
        self._reload()
        self.list.setCurrentRow(self.list.count() - 1)

    def _rename(self) -> None:
        cat = self._current()
        if cat is None:
            return
        name, ok = QInputDialog.getText(self, "Rename category", "Name:", text=cat.name)
        if ok and name.strip():
            cat.name = name.strip()
            self._reload()

    def _color(self) -> None:
        cat = self._current()
        if cat is None:
            return
        color = QColorDialog.getColor(QColor(cat.color), self, "Category color")
        if color.isValid():
            cat.color = color.name()
            self._reload()

    def _delete(self) -> None:
        cat = self._current()
        if cat is None:
            return
        n = self._usage_count(cat.id)
        if n > 0:
            QMessageBox.information(
                self, "Category in use",
                f"'{cat.name}' is used by {n} entr{'y' if n == 1 else 'ies'} "
                "and cannot be deleted.")
            return
        self._categories.remove(cat)
        self._reload()


class TemplateManagerDialog(QDialog):
    """Edits the templates list in place. Caller saves afterwards."""

    def __init__(self, templates: list[DayTemplate], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Templates")
        self._templates = templates

        self.list = QListWidget()
        self._reload()

        btn_new = QPushButton("New…")
        btn_rename = QPushButton("Rename…")
        btn_dup = QPushButton("Duplicate")
        btn_delete = QPushButton("Delete")
        btn_new.clicked.connect(self._new)
        btn_rename.clicked.connect(self._rename)
        btn_dup.clicked.connect(self._duplicate)
        btn_delete.clicked.connect(self._delete)

        side = QVBoxLayout()
        for b in (btn_new, btn_rename, btn_dup, btn_delete):
            side.addWidget(b)
        side.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.clicked.connect(self.accept)

        top = QHBoxLayout()
        top.addWidget(self.list, 1)
        top.addLayout(side)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(buttons)

    def _reload(self) -> None:
        self.list.clear()
        for t in self._templates:
            item = QListWidgetItem(t.name)
            item.setData(Qt.ItemDataRole.UserRole, t.id)
            self.list.addItem(item)

    def _current(self) -> DayTemplate | None:
        item = self.list.currentItem()
        if item is None:
            return None
        tid = item.data(Qt.ItemDataRole.UserRole)
        return next((t for t in self._templates if t.id == tid), None)

    def _new(self) -> None:
        name, ok = QInputDialog.getText(self, "New template", "Name:")
        if ok and name.strip():
            self._templates.append(DayTemplate(id=new_id(), name=name.strip()))
            self._reload()
            self.list.setCurrentRow(self.list.count() - 1)

    def _rename(self) -> None:
        tpl = self._current()
        if tpl is None:
            return
        name, ok = QInputDialog.getText(self, "Rename template", "Name:", text=tpl.name)
        if ok and name.strip():
            tpl.name = name.strip()
            self._reload()

    def _duplicate(self) -> None:
        tpl = self._current()
        if tpl is None:
            return
        copy = DayTemplate(
            id=new_id(),
            name=f"{tpl.name} (copy)",
            entries=tpl.copy_entries(new_ids=True),
        )
        self._templates.append(copy)
        self._reload()
        self.list.setCurrentRow(self.list.count() - 1)

    def _delete(self) -> None:
        tpl = self._current()
        if tpl is None:
            return
        if len(self._templates) <= 1:
            QMessageBox.information(self, "Cannot delete",
                                    "At least one template must exist.")
            return
        if QMessageBox.question(
                self, "Delete template",
                f"Delete template '{tpl.name}'? Days you already adjusted keep "
                "their own copy and are not affected.",
        ) == QMessageBox.StandardButton.Yes:
            self._templates.remove(tpl)
            self._reload()


class PreferencesDialog(QDialog):
    """Day start/end range. Returns values via day_range() after accept."""

    def __init__(self, day_start: int, day_end: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")

        self.start_edit = QTimeEdit(_min_to_time(day_start))
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit(_min_to_time(day_end))
        self.end_edit.setDisplayFormat("HH:mm")

        form = QFormLayout()
        form.addRow("Day starts at:", self.start_edit)
        form.addRow("Day ends at:", self.end_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._try_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _try_accept(self) -> None:
        s, e = self.day_range()
        if e <= s:
            QMessageBox.warning(self, "Invalid range",
                                "Day end must be after day start.")
            return
        self.accept()

    def day_range(self) -> tuple[int, int]:
        return (_time_to_min(self.start_edit.time()),
                _time_to_min(self.end_edit.time(), end_of_day=True))
