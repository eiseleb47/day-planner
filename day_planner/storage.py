"""JSON persistence under the XDG data dir (~/.local/share/day_planner/)."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from day_planner.models import Category, DayOverride, DayTemplate, Entry, new_id

VERSION = 1

DEFAULT_CATEGORIES = [
    ("Work", "#4a90d9"),
    ("Chores", "#c9803a"),
    ("Leisure", "#5aa864"),
    ("Meals", "#b05fb0"),
    ("Sleep", "#6b6f9e"),
]


def data_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    d = Path(base) / "day_planner"
    (d / "days").mkdir(parents=True, exist_ok=True)
    return d


def _write_json(path: Path, payload: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_categories() -> list[Category]:
    d = _read_json(data_dir() / "categories.json")
    if d is None:
        cats = [Category(id=new_id(), name=n, color=c) for n, c in DEFAULT_CATEGORIES]
        save_categories(cats)
        return cats
    return [Category.from_dict(c) for c in d.get("categories", [])]


def save_categories(cats: list[Category]) -> None:
    _write_json(
        data_dir() / "categories.json",
        {"version": VERSION, "categories": [c.to_dict() for c in cats]},
    )


def _starter_template(categories: list[Category]) -> DayTemplate:
    by_name = {c.name: c.id for c in categories}
    first = categories[0].id if categories else ""

    def cat(name: str) -> str:
        return by_name.get(name, first)

    return DayTemplate(
        id=new_id(),
        name="Default",
        entries=[
            Entry(new_id(), "Breakfast", cat("Meals"), 7 * 60, 7 * 60 + 30),
            Entry(new_id(), "Work", cat("Work"), 8 * 60, 12 * 60),
            Entry(new_id(), "Lunch", cat("Meals"), 12 * 60, 13 * 60),
            Entry(new_id(), "Work", cat("Work"), 13 * 60, 17 * 60),
            Entry(new_id(), "Free time", cat("Leisure"), 17 * 60, 22 * 60),
        ],
    )


def load_templates(categories: list[Category] | None = None) -> list[DayTemplate]:
    d = _read_json(data_dir() / "templates.json")
    if d is None:
        templates = [_starter_template(categories or [])]
        save_templates(templates)
        return templates
    return [DayTemplate.from_dict(t) for t in d.get("templates", [])]


def save_templates(templates: list[DayTemplate]) -> None:
    _write_json(
        data_dir() / "templates.json",
        {"version": VERSION, "templates": [t.to_dict() for t in templates]},
    )


def _day_path(date: datetime.date) -> Path:
    return data_dir() / "days" / f"{date.isoformat()}.json"


def load_day(date: datetime.date) -> DayOverride | None:
    d = _read_json(_day_path(date))
    return DayOverride.from_dict(d) if d else None


def save_day(override: DayOverride) -> None:
    payload = {"version": VERSION, **override.to_dict()}
    _write_json(_day_path(datetime.date.fromisoformat(override.date)), payload)


def delete_day(date: datetime.date) -> None:
    _day_path(date).unlink(missing_ok=True)


def day_has_override(date: datetime.date) -> bool:
    return _day_path(date).exists()
