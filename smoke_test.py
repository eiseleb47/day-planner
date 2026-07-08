"""Offscreen smoke test: boots the app, exercises core logic, saves screenshots."""

import datetime
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

from day_planner import ORG_NAME

app = QApplication(sys.argv)
app.setOrganizationName(ORG_NAME)
app.setApplicationName(ORG_NAME)

from day_planner import storage
from day_planner.main_window import MainWindow
from day_planner.models import DayOverride

print("data dir:", storage.data_dir())

win = MainWindow()
win.resize(600, 900)
win.show()
app.processEvents()

win.grab().save("/tmp/day_planner_day.png")
print("entries shown:", len(win.current_entries))
print("templates:", [t.name for t in win.templates])
print("categories:", [c.name for c in win.categories])

# simulate a drag commit: move first entry 30 min later, persist as day override
today = datetime.date.today()
assert not storage.day_has_override(today), "expected pristine day"
e = win.current_entries[0]
e.start_min += 30
e.end_min += 30
win.scene.finish_edit()
app.processEvents()
assert storage.day_has_override(today), "override file should exist after edit"
ov = storage.load_day(today)
assert ov.entries[0].start_min == e.start_min
print("override saved OK:", storage.data_dir() / "days" / f"{today.isoformat()}.json")

# template must be untouched
tpl = win._current_template()
assert tpl.entries[0].start_min == e.start_min - 30, "template must be unchanged"
print("template untouched OK")

# reset day
storage.delete_day(today)
win._load_day(animate=False)
app.processEvents()
assert not win.day_is_override
assert win.current_entries[0].start_min == tpl.entries[0].start_min
print("reset day OK")

# template mode: edit template, check it saves
win.act_edit_template.setChecked(True)
app.processEvents()
win.grab().save("/tmp/day_planner_template.png")
t0 = win.current_entries[0]
t0.end_min += 30
win.scene.finish_edit()
app.processEvents()
reloaded = storage.load_templates()
assert reloaded[0].entries[0].end_min == t0.end_min, "template edit must persist"
print("template edit persisted OK")
# revert the template edit to leave clean state
t0.end_min -= 30
win.scene.finish_edit()
app.processEvents()
win.act_edit_template.setChecked(False)
app.processEvents()

# lane layout: overlapping entries share width
from day_planner.models import Entry, new_id
a = Entry(new_id(), "A", win.categories[0].id, 600, 720)
b = Entry(new_id(), "B", win.categories[1].id, 660, 780)
layout = win.scene._compute_layout([a, b])
ra, rb = layout[a.id], layout[b.id]
assert abs(ra.width() - rb.width()) < 1 and ra.x() != rb.x(), "expected 2 lanes"
print("lane layout OK")

# snapping anchored at day start
win.scene.increment = 90
assert win.scene.snap_min(6 * 60 + 50) == 6 * 60 + 90  # 06:50 -> 07:30 at 1:30h grid
win.scene.increment = 30

# clean up the day override created above (finish_edit re-saved nothing in day mode? guard)
storage.delete_day(today)
print("ALL OK")
