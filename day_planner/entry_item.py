"""EntryItem: one colored block on the timetable.

Dragging is fully custom (no ItemIsMovable): vertical-only, with live snapped
preview times painted on the block. The scene provides all coordinate mapping.
"""

from __future__ import annotations

import enum

from PySide6.QtCore import Property, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QGraphicsObject, QGraphicsSceneMouseEvent, QMenu

from day_planner.models import Entry, fmt_min

EDGE_PX = 6.0


class DragMode(enum.Enum):
    NONE = 0
    MOVE = 1
    RESIZE_TOP = 2
    RESIZE_BOTTOM = 3
    RIPPLE = 4


class EntryItem(QGraphicsObject):
    def __init__(self, entry: Entry):
        super().__init__()
        self.entry = entry
        self._w = 100.0
        self._h = 40.0
        self._mode = DragMode.NONE
        self._moved = False
        self._press_scene_y = 0.0
        self._orig_start = 0
        self._orig_end = 0
        # preview times shown while dragging: (start_min, end_min) or None
        self._preview: tuple[int, int] | None = None
        # ripple set: list of (item, orig_start, orig_end), includes self
        self._ripple: list[tuple["EntryItem", int, int]] = []
        self.setFlag(QGraphicsObject.GraphicsItemFlag.ItemIsSelectable)
        self.setAcceptHoverEvents(True)
        self.setZValue(1)

    # -- animatable geometry properties -------------------------------------

    def _get_block_height(self) -> float:
        return self._h

    def _set_block_height(self, v: float) -> None:
        self.prepareGeometryChange()
        self._h = float(v)
        self.update()

    blockHeight = Property(float, _get_block_height, _set_block_height)

    def _get_block_width(self) -> float:
        return self._w

    def _set_block_width(self, v: float) -> None:
        self.prepareGeometryChange()
        self._w = float(v)
        self.update()

    blockWidth = Property(float, _get_block_width, _set_block_width)

    def apply_rect(self, r: QRectF) -> None:
        self.prepareGeometryChange()
        self.setPos(r.x(), r.y())
        self._w = r.width()
        self._h = r.height()
        self.update()

    def rect(self) -> QRectF:
        return QRectF(self.x(), self.y(), self._w, self._h)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._w, self._h)

    # -- painting ------------------------------------------------------------

    def paint(self, painter: QPainter, option, widget=None) -> None:
        sc = self.scene()
        cat = sc.category_for(self.entry.category_id)
        base = QColor(cat.color) if cat else QColor("#909090")
        fill = QColor(base)
        fill.setAlpha(210)

        r = QRectF(0.5, 0.5, self._w - 1.0, self._h - 1.0)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isSelected():
            pen = QPen(option.palette.highlight().color(), 2)
        else:
            pen = QPen(base.darker(135), 1)
        painter.setPen(pen)
        painter.setBrush(fill)
        radius = min(8.0, self._h / 2 - 1) if self._h > 4 else 2.0
        painter.drawRoundedRect(r, radius, radius)

        text_color = Qt.GlobalColor.black if base.lightnessF() > 0.55 else Qt.GlobalColor.white
        painter.setPen(text_color)

        s, e = self._preview if self._preview else (self.entry.start_min, self.entry.end_min)
        time_str = f"{fmt_min(s)}–{fmt_min(e)}"
        inner = r.adjusted(7, 2, -7, -2)
        if inner.width() < 10:
            return

        title_font = painter.font()
        title_font.setBold(True)
        title_font.setPointSizeF(title_font.pointSizeF() * 1.5)
        time_font = painter.font()
        time_font.setPointSizeF(time_font.pointSizeF() * 1.1)
        fm_title = QFontMetricsF(title_font)
        fm_time = QFontMetricsF(time_font)

        two_line_h = fm_title.height() + fm_time.height()
        if self._h >= two_line_h + 10:
            # title and time stacked, centered as a group in the block
            top = inner.y() + (inner.height() - two_line_h) / 2
            painter.setFont(title_font)
            title = fm_title.elidedText(
                self.entry.title, Qt.TextElideMode.ElideRight, inner.width())
            painter.drawText(
                QRectF(inner.x(), top, inner.width(), fm_title.height()),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                title,
            )
            painter.setFont(time_font)
            painter.drawText(
                QRectF(inner.x(), top + fm_title.height(), inner.width(), fm_time.height()),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                time_str,
            )
        else:
            # single centered line: title and time side by side
            time_w = fm_time.horizontalAdvance(time_str)
            title = fm_title.elidedText(
                self.entry.title, Qt.TextElideMode.ElideRight,
                max(0.0, inner.width() - time_w - 12),
            )
            title_w = fm_title.horizontalAdvance(title)
            total_w = title_w + 12 + time_w
            x = inner.x() + max(0.0, (inner.width() - total_w) / 2)
            painter.setFont(title_font)
            painter.drawText(
                QRectF(x, inner.y(), title_w, inner.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                title,
            )
            painter.setFont(time_font)
            painter.drawText(
                QRectF(x + title_w + 12, inner.y(), time_w, inner.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                time_str,
            )

    # -- hover cursors ---------------------------------------------------------

    def hoverMoveEvent(self, event) -> None:
        y = event.pos().y()
        if y <= EDGE_PX or y >= self._h - EDGE_PX:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().hoverMoveEvent(event)

    # -- drag state machine ------------------------------------------------------

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mousePressEvent(event)  # selection handling
        if event.button() != Qt.MouseButton.LeftButton:
            return
        sc = self.scene()
        self._press_scene_y = event.scenePos().y()
        self._orig_start = self.entry.start_min
        self._orig_end = self.entry.end_min
        self._moved = False
        y = event.pos().y()
        if y <= EDGE_PX:
            self._mode = DragMode.RESIZE_TOP
        elif y >= self._h - EDGE_PX:
            self._mode = DragMode.RESIZE_BOTTOM
        elif event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._mode = DragMode.RIPPLE
            self._ripple = [
                (it, it.entry.start_min, it.entry.end_min)
                for it in sc.items_from(self.entry.start_min)
            ]
        else:
            self._mode = DragMode.MOVE
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._mode == DragMode.NONE:
            return
        sc = self.scene()
        delta = (event.scenePos().y() - self._press_scene_y) / sc.px_per_min
        if abs(delta) > 0.5:
            self._moved = True
        inc = sc.increment
        rmin, rmax = sc.range_min, sc.range_max

        if self._mode == DragMode.MOVE:
            dur = self._orig_end - self._orig_start
            ns = _clamp(self._orig_start + delta, rmin, rmax - dur)
            self.setY(sc.y_from_min(ns))
            snapped = _clamp(sc.snap_min(round(ns)), rmin, rmax - dur)
            self._preview = (int(snapped), int(snapped) + dur)

        elif self._mode == DragMode.RESIZE_TOP:
            ns = _clamp(self._orig_start + delta, rmin, self._orig_end - inc)
            self.prepareGeometryChange()
            self.setY(sc.y_from_min(ns))
            self._h = (self._orig_end - ns) * sc.px_per_min
            snapped = int(_clamp(sc.snap_min(round(ns)), rmin, self._orig_end - inc))
            self._preview = (snapped, self._orig_end)

        elif self._mode == DragMode.RESIZE_BOTTOM:
            ne = _clamp(self._orig_end + delta, self._orig_start + inc, rmax)
            self.prepareGeometryChange()
            self._h = (ne - self._orig_start) * sc.px_per_min
            snapped = int(_clamp(sc.snap_min(round(ne)), self._orig_start + inc, rmax))
            self._preview = (self._orig_start, snapped)

        elif self._mode == DragMode.RIPPLE:
            first = min(s for _, s, _ in self._ripple)
            last_end = max(e for _, _, e in self._ripple)
            d = _clamp(delta, rmin - first, rmax - last_end)
            sd = sc.snap_min(round(self._orig_start + d)) - self._orig_start
            sd = int(_clamp(sd, rmin - first, rmax - last_end))
            for it, os_, oe_ in self._ripple:
                it.setY(sc.y_from_min(os_ + d))
                it._preview = (os_ + sd, oe_ + sd)
                it.update()

        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        mode, self._mode = self._mode, DragMode.NONE
        ripple, self._ripple = self._ripple, []
        if mode == DragMode.MOVE:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        if mode == DragMode.NONE:
            return
        sc = self.scene()
        if not self._moved:
            self._preview = None
            sc.relayout()  # restore exact geometry after a click-without-drag
            return
        # The preview is by definition "where you'll land" — commit it.
        if mode == DragMode.RIPPLE:
            for it, _, _ in ripple:
                if it._preview:
                    it.entry.start_min, it.entry.end_min = it._preview
                it._preview = None
        elif self._preview:
            self.entry.start_min, self.entry.end_min = self._preview
        self._preview = None
        sc.finish_edit()

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.scene().edit_requested.emit(self.entry.id)
        event.accept()

    def contextMenuEvent(self, event) -> None:
        sc = self.scene()
        menu = QMenu()
        act_edit = menu.addAction("Edit…")
        act_dup = menu.addAction("Duplicate")
        menu.addSeparator()
        act_del = menu.addAction("Delete")
        chosen = menu.exec(event.screenPos())
        if chosen is act_edit:
            sc.edit_requested.emit(self.entry.id)
        elif chosen is act_dup:
            sc.duplicate_requested.emit(self.entry.id)
        elif chosen is act_del:
            sc.delete_requested.emit(self.entry.id)
        event.accept()


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))
