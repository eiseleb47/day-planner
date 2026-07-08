"""TimelineScene / TimelineView: the timetable canvas.

The scene knows nothing about templates, dates, or files — it shows a
list[Entry], lets the user manipulate it, and emits change signals.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPainter, QPen, QTransform
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsScene, QGraphicsView

from day_planner.entry_item import EntryItem
from day_planner.models import Category, Entry, fmt_min

PX_PER_MIN = 2.0
LANE_GAP = 3.0
PAD_Y = 14.0  # breathing room above/below the day range
RULER_FRACTION = 0.5  # timestamps and activities split the width 50/50


class TimelineScene(QGraphicsScene):
    entries_edited = Signal()          # geometry/content committed -> persist
    edit_requested = Signal(str)       # entry id
    duplicate_requested = Signal(str)  # entry id
    delete_requested = Signal(str)     # entry id
    create_requested = Signal(int, int)  # snapped start_min, end_min

    def __init__(self, parent=None):
        super().__init__(parent)
        self.px_per_min = PX_PER_MIN
        self.day_start = 6 * 60
        self.day_end = 23 * 60
        self.increment = 30
        self.range_min = self.day_start
        self.range_max = self.day_end
        self._categories: dict[str, Category] = {}
        self._entries: list[Entry] = []
        self._items: dict[str, EntryItem] = {}
        self._width = 400.0
        self.ruler_w = self._width * RULER_FRACTION
        # running transition state
        self._transition: QParallelAnimationGroup | None = None
        self._final_rects: list[tuple[EntryItem, QRectF]] = []
        self._removing: list[EntryItem] = []
        # rubber-band creation state
        self._create_anchor_y: float | None = None
        self._create_rect: QGraphicsRectItem | None = None

    # -- coordinate mapping --------------------------------------------------

    def y_from_min(self, m: float) -> float:
        return (m - self.range_min) * self.px_per_min

    def min_from_y(self, y: float) -> float:
        return self.range_min + y / self.px_per_min

    def snap_min(self, m: float) -> int:
        k = round((m - self.day_start) / self.increment)
        return int(self.day_start + k * self.increment)

    def snap_floor(self, m: float) -> int:
        k = math.floor((m - self.day_start) / self.increment)
        return int(self.day_start + k * self.increment)

    def snap_ceil(self, m: float) -> int:
        k = math.ceil((m - self.day_start) / self.increment)
        return int(self.day_start + k * self.increment)

    # -- lookups used by items -------------------------------------------------

    def category_for(self, cat_id: str) -> Category | None:
        return self._categories.get(cat_id)

    def items_from(self, start_min: int) -> list[EntryItem]:
        """All entry items starting at or after start_min (ripple set)."""
        return sorted(
            (it for it in self._items.values() if it.entry.start_min >= start_min),
            key=lambda it: it.entry.start_min,
        )

    def selected_entry_ids(self) -> list[str]:
        return [it.entry.id for it in self.selectedItems() if isinstance(it, EntryItem)]

    # -- configuration -----------------------------------------------------------

    def set_config(self, day_start: int, day_end: int, increment: int,
                   categories: list[Category]) -> None:
        self.day_start = day_start
        self.day_end = day_end
        self.increment = max(5, increment)
        self._categories = {c.id: c for c in categories}
        self.set_entries(self._entries, animate=True)

    def set_view_width(self, w: float) -> None:
        self._width = max(200.0, w)
        self.ruler_w = self._width * RULER_FRACTION
        self._apply_scene_rect()
        self._apply_layout(self._compute_layout(self._entries))
        self.update()

    def _recompute_range(self) -> None:
        rmin, rmax = self.day_start, self.day_end
        for e in self._entries:
            if e.start_min < rmin:
                rmin = self.day_start + math.floor(
                    (e.start_min - self.day_start) / self.increment) * self.increment
            if e.end_min > rmax:
                rmax = self.day_start + math.ceil(
                    (e.end_min - self.day_start) / self.increment) * self.increment
        self.range_min = max(0, int(rmin))
        self.range_max = min(24 * 60, int(rmax))

    def _apply_scene_rect(self) -> None:
        h = (self.range_max - self.range_min) * self.px_per_min
        self.setSceneRect(0, -PAD_Y, self._width, h + 2 * PAD_Y)

    # -- lane layout ------------------------------------------------------------

    def _compute_layout(self, entries: list[Entry]) -> dict[str, QRectF]:
        """Greedy interval partitioning: overlapping entries share the width."""
        area_l = self.ruler_w
        area_w = max(60.0, self._width - area_l)
        result: dict[str, QRectF] = {}
        ordered = sorted(entries, key=lambda e: (e.start_min, e.end_min))
        cluster: list[tuple[Entry, int]] = []  # (entry, lane)
        lane_ends: list[int] = []

        def flush() -> None:
            n = max(1, len(lane_ends))
            lane_w = area_w / n
            for e, lane in cluster:
                # blocks span the full area; the gap exists only between lanes
                left = area_l + lane * lane_w + (LANE_GAP / 2 if lane > 0 else 0)
                right = area_l + (lane + 1) * lane_w - (LANE_GAP / 2 if lane < n - 1 else 0)
                result[e.id] = QRectF(
                    left,
                    self.y_from_min(e.start_min),
                    right - left,
                    e.duration * self.px_per_min,
                )
            cluster.clear()
            lane_ends.clear()

        for e in ordered:
            if lane_ends and e.start_min >= max(lane_ends):
                flush()
            for i, end in enumerate(lane_ends):
                if end <= e.start_min:
                    lane_ends[i] = e.end_min
                    cluster.append((e, i))
                    break
            else:
                lane_ends.append(e.end_min)
                cluster.append((e, len(lane_ends) - 1))
        flush()
        return result

    def relayout(self) -> None:
        self._apply_layout(self._compute_layout(self._entries))

    def _apply_layout(self, layout: dict[str, QRectF]) -> None:
        for eid, rect in layout.items():
            if eid in self._items:
                self._items[eid].apply_rect(rect)

    # -- entry list management (with transitions) -----------------------------------

    def set_entries(self, entries: list[Entry], animate: bool = False,
                    duration: int = 200) -> None:
        self._finish_transition()
        self._entries = entries
        self._recompute_range()
        self._apply_scene_rect()
        layout = self._compute_layout(entries)
        new_ids = {e.id for e in entries}

        removed = [self._items.pop(eid) for eid in list(self._items) if eid not in new_ids]
        created: list[EntryItem] = []
        for e in entries:
            item = self._items.get(e.id)
            if item is None:
                item = EntryItem(e)
                self.addItem(item)
                item.apply_rect(layout[e.id])
                self._items[e.id] = item
                created.append(item)
            else:
                item.entry = e  # rebind: same id, possibly a different object

        if not animate:
            for it in removed:
                self.removeItem(it)
            self._apply_layout(layout)
            self.update()
            return

        group = QParallelAnimationGroup(self)
        for it in created:
            it.setOpacity(0.0)
            group.addAnimation(_anim(it, b"opacity", 1.0, duration))
        for it in removed:
            it.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            group.addAnimation(_anim(it, b"opacity", 0.0, duration))
        for e in entries:
            it = self._items[e.id]
            if it in created:
                continue
            target = layout[e.id]
            if it.pos() != target.topLeft():
                group.addAnimation(_anim(it, b"pos", target.topLeft(), duration))
            if abs(it._h - target.height()) > 0.5:
                group.addAnimation(_anim(it, b"blockHeight", target.height(), duration))
            if abs(it._w - target.width()) > 0.5:
                group.addAnimation(_anim(it, b"blockWidth", target.width(), duration))

        self._final_rects = [(self._items[e.id], layout[e.id]) for e in entries]
        self._removing = removed
        self._transition = group
        group.finished.connect(self._on_transition_finished)
        group.start()
        self.update()

    def finish_edit(self) -> None:
        """Called by items after committing a drag: glide to snapped slots, notify."""
        self.set_entries(self._entries, animate=True, duration=120)
        self.entries_edited.emit()

    def _on_transition_finished(self) -> None:
        for it in self._removing:
            self.removeItem(it)
        self._removing = []
        self._final_rects = []
        if self._transition is not None:
            self._transition.deleteLater()
            self._transition = None

    def _finish_transition(self) -> None:
        """Stop a running transition and jump everything to its end state."""
        if self._transition is None:
            return
        t = self._transition
        self._transition = None
        t.stop()
        t.deleteLater()
        for it, rect in self._final_rects:
            it.apply_rect(rect)
            it.setOpacity(1.0)
        self._final_rects = []
        for it in self._removing:
            self.removeItem(it)
        self._removing = []

    # -- background: ruler + grid ---------------------------------------------------

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        pal = QGuiApplication.palette()
        painter.fillRect(rect, pal.base())

        grid = QColor(pal.mid().color())
        grid.setAlpha(70)
        hour = QColor(pal.mid().color())
        hour.setAlpha(160)
        label_color = QColor(pal.text().color())
        label_color.setAlpha(170)

        # timestamps scale with the grid row height and sit centered in the left half
        row_px = self.increment * self.px_per_min
        label_font = painter.font()
        label_font.setPixelSize(int(max(16, min(44, row_px * 0.5))))
        painter.setFont(label_font)

        right = self.sceneRect().right()
        k0 = math.ceil((self.range_min - self.day_start) / self.increment)
        k1 = math.floor((self.range_max - self.day_start) / self.increment)
        for k in range(k0, k1 + 1):
            m = self.day_start + k * self.increment
            y = self.y_from_min(m)
            heavy = m % 60 == 0
            painter.setPen(QPen(hour if heavy else grid, 1))
            painter.drawLine(QPointF(self.ruler_w, y), QPointF(right, y))
            painter.setPen(label_color)
            painter.drawText(
                QRectF(0, y - row_px / 2, self.ruler_w, row_px),
                Qt.AlignmentFlag.AlignCenter,
                fmt_min(m),
            )
        painter.setPen(QPen(hour, 1))
        painter.drawLine(QPointF(self.ruler_w, self.y_from_min(self.range_min)),
                         QPointF(self.ruler_w, self.y_from_min(self.range_max)))

        if not self._entries:
            painter.setPen(label_color)
            hint_font = painter.font()
            hint_font.setPointSizeF(hint_font.pointSizeF() * 1.2)
            painter.setFont(hint_font)
            painter.drawText(
                self.sceneRect().adjusted(self.ruler_w, 0, 0, 0),
                Qt.AlignmentFlag.AlignCenter,
                "Drag on the timeline or press Ctrl+N\nto add an entry",
            )

    # -- rubber-band creation on empty area --------------------------------------------

    def mousePressEvent(self, event) -> None:
        if (event.button() == Qt.MouseButton.LeftButton
                and event.scenePos().x() > self.ruler_w
                and self.itemAt(event.scenePos(), QTransform()) is None):
            self._create_anchor_y = event.scenePos().y()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (self._create_anchor_y is not None
                and event.buttons() & Qt.MouseButton.LeftButton):
            y0, y1 = sorted((self._create_anchor_y, event.scenePos().y()))
            if y1 - y0 > 6 or self._create_rect is not None:
                s, e = self._creation_range(y0, y1)
                if self._create_rect is None:
                    pal = QGuiApplication.palette()
                    c = pal.highlight().color()
                    fill = QColor(c)
                    fill.setAlpha(60)
                    self._create_rect = QGraphicsRectItem()
                    self._create_rect.setBrush(QBrush(fill))
                    self._create_rect.setPen(QPen(c, 1, Qt.PenStyle.DashLine))
                    self._create_rect.setZValue(5)
                    self.addItem(self._create_rect)
                self._create_rect.setRect(
                    self.ruler_w, self.y_from_min(s),
                    self._width - self.ruler_w,
                    (e - s) * self.px_per_min,
                )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._create_anchor_y is not None and event.button() == Qt.MouseButton.LeftButton:
            anchor = self._create_anchor_y
            self._create_anchor_y = None
            if self._create_rect is not None:
                self.removeItem(self._create_rect)
                self._create_rect = None
                y0, y1 = sorted((anchor, event.scenePos().y()))
                s, e = self._creation_range(y0, y1)
                if e > s:
                    self.create_requested.emit(s, e)
        super().mouseReleaseEvent(event)

    def _creation_range(self, y0: float, y1: float) -> tuple[int, int]:
        s = max(self.range_min, self.snap_floor(self.min_from_y(y0)))
        e = min(self.range_max, self.snap_ceil(self.min_from_y(y1)))
        if e <= s:
            e = min(self.range_max, s + self.increment)
        return s, e


class TimelineView(QGraphicsView):
    def __init__(self, scene: TimelineScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.scene().set_view_width(self.viewport().width())

    def scroll_to_minute(self, m: int) -> None:
        self.centerOn(0, self.scene().y_from_min(m))


def _anim(target, prop: bytes, end, duration: int) -> QPropertyAnimation:
    a = QPropertyAnimation(target, prop)
    a.setEndValue(end)
    a.setDuration(duration)
    a.setEasingCurve(QEasingCurve.Type.OutCubic)
    return a
