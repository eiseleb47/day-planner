"""Data model: all times are int minutes-from-midnight, ids are uuid4 hex."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from PySide6.QtCore import QSettings


def new_id() -> str:
    return uuid.uuid4().hex


def fmt_min(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass
class Category:
    id: str
    name: str
    color: str  # "#RRGGBB"

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "color": self.color}

    @classmethod
    def from_dict(cls, d: dict) -> "Category":
        return cls(id=d["id"], name=d["name"], color=d["color"])


@dataclass
class Entry:
    id: str
    title: str
    category_id: str
    start_min: int
    end_min: int  # exclusive; invariant end_min > start_min

    @property
    def duration(self) -> int:
        return self.end_min - self.start_min

    def copy(self, *, new_ids: bool = False) -> "Entry":
        return Entry(
            id=new_id() if new_ids else self.id,
            title=self.title,
            category_id=self.category_id,
            start_min=self.start_min,
            end_min=self.end_min,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category_id": self.category_id,
            "start_min": self.start_min,
            "end_min": self.end_min,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Entry":
        return cls(
            id=d["id"],
            title=d["title"],
            category_id=d["category_id"],
            start_min=int(d["start_min"]),
            end_min=int(d["end_min"]),
        )


@dataclass
class DayTemplate:
    id: str
    name: str
    entries: list[Entry] = field(default_factory=list)

    def copy_entries(self, *, new_ids: bool = False) -> list[Entry]:
        return [e.copy(new_ids=new_ids) for e in self.entries]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "entries": [e.to_dict() for e in self.entries],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DayTemplate":
        return cls(
            id=d["id"],
            name=d["name"],
            entries=[Entry.from_dict(e) for e in d.get("entries", [])],
        )


@dataclass
class DayOverride:
    date: str  # ISO "2026-07-08"
    template_id: str
    entries: list[Entry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "template_id": self.template_id,
            "entries": [e.to_dict() for e in self.entries],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DayOverride":
        return cls(
            date=d["date"],
            template_id=d.get("template_id", ""),
            entries=[Entry.from_dict(e) for e in d.get("entries", [])],
        )


class Settings:
    """Typed wrapper around QSettings with defaults."""

    def __init__(self) -> None:
        self._s = QSettings()

    def _int(self, key: str, default: int) -> int:
        return int(self._s.value(key, default))

    @property
    def increment(self) -> int:
        return self._int("increment", 30)

    @increment.setter
    def increment(self, v: int) -> None:
        self._s.setValue("increment", v)

    @property
    def day_start(self) -> int:
        return self._int("day_start", 6 * 60)

    @day_start.setter
    def day_start(self, v: int) -> None:
        self._s.setValue("day_start", v)

    @property
    def day_end(self) -> int:
        return self._int("day_end", 23 * 60)

    @day_end.setter
    def day_end(self, v: int) -> None:
        self._s.setValue("day_end", v)

    @property
    def last_template_id(self) -> str:
        return str(self._s.value("last_template_id", ""))

    @last_template_id.setter
    def last_template_id(self, v: str) -> None:
        self._s.setValue("last_template_id", v)

    @property
    def window_geometry(self) -> bytes | None:
        v = self._s.value("window_geometry")
        return v if v else None

    @window_geometry.setter
    def window_geometry(self, v: bytes) -> None:
        self._s.setValue("window_geometry", v)
