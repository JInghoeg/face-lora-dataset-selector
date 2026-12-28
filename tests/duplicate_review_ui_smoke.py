"""Real-Qt production smoke for the approved Duplicate Review v0.4 UI."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from typing import Optional
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QObject, QPoint, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "ui" / "qt" / "duplicate_review.py"
SPEC = importlib.util.spec_from_file_location("duplicate_review_under_test", MODULE_PATH)
duplicate_review = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(duplicate_review)
DuplicateReviewDialog = duplicate_review.DuplicateReviewDialog


@dataclass
class FakeRecord:
    sample_id: str
    path: Path
    status: str
    duplicate_group: int
    width: int
    height: int
    file_size: int
    face_quality: float
    brisque: float
    blur: float
    person_scale: str
    angle_class: str
    eligibility: str = "PASS"
    duplicate_ignore: bool = False
    manual_status: Optional[str] = None


class FakeThemeController(QObject):
    resolved_changed = Signal(str)

    def __init__(self, resolved="light"):
        super().__init__()
        self.preference = resolved
        self.resolved = resolved

    def set_preference(self, value):
        self.preference = value
        resolved = value if value in ("light", "dark") else "light"
        if resolved != self.resolved:
            self.resolved = resolved
            self.resolved_changed.emit(resolved)
        return self.resolved

    def toggle(self):
        return self.set_preference(
            "light" if self.resolved == "dark" else "dark"
        )


class FakeBackend:
    duplicate_ignored_group_id = -1

    def __init__(self, reviewed=None):
        self.reviewed = set(reviewed or ())

    def duplicate_group_ids(self, records):
        return sorted(
            {
                r.duplicate_group
                for r in records
                if r.duplicate_group and not r.duplicate_ignore
            }
        )

    def duplicate_group_members(self, records, group_id):
        if group_id == self.duplicate_ignored_group_id:
            return [r for r in records if r.duplicate_ignore]
        return [
            r
            for r in records
            if r.duplicate_group == group_id and not r.duplicate_ignore
        ]

    def duplicate_group_reviewed(self, records, group_id):
        return group_id in self.reviewed

    def duplicate_keep_best(self, records, group_id):
        members = self.duplicate_group_members(records, group_id)
        if not members:
            return False
        for index, record in enumerate(members):
            record.status = "推荐" if index == 0 else "淘汰"
        self.reviewed.add(group_id)
        return True

    def duplicate_apply_checked(self, records, group_id, selected):
        members = self.duplicate_group_members(records, group_id)
        if not members:
            return False
        for record in members:
            record.status = "推荐" if record.sample_id in selected else "淘汰"
        if group_id != self.duplicate_ignored_group_id:
            self.reviewed.add(group_id)
        return True

    def duplicate_apply_all_groups(self, records, selected):
        for record in records:
            if not record.duplicate_ignore and record.duplicate_group:
                record.status = "推荐" if record.sample_id in selected else "淘汰"
        self.reviewed.update(self.duplicate_group_ids(records))
        return True

    def duplicate_keep_all(self, records, group_id):
        members = self.duplicate_group_members(records, group_id)
        if not members:
            return False
        for record in members:
            record.status = "推荐"
        if group_id != self.duplicate_ignored_group_id:
            self.reviewed.add(group_id)
        return True

    def duplicate_restore_auto(self, records, group_id):
        members = self.duplicate_group_members(records, group_id)
        if not members:
            return False
        for record in members:
            record.status = "备选"
        self.reviewed.discard(group_id)
        return True

    def duplicate_set_ignored(self, records, selected, ignored):
        changed = False
        for record in records:
            if record.sample_id in selected and record.duplicate_ignore != ignored:
                record.duplicate_ignore = ignored
                changed = True
        return changed


def make_image(path: Path, size: tuple[int, int], seed: int):
    w, h = size
    image = Image.new("RGB", (w, h), (230 - seed * 4, 220, 205 + seed * 2))
    draw = ImageDraw.Draw(image)
    margin = max(18, int(min(w, h) * 0.08))
    draw.rounded_rectangle(
        (margin, margin, w - margin, h - margin),
        radius=max(16, margin // 2),
        fill=(190 - seed * 2, 170 + seed, 155 + seed * 3),
    )
    cx, cy = w // 2, int(h * 0.40)
    radius = max(28, int(min(w, h) * 0.18))
    draw.ellipse(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        fill=(242, 214 - seed, 196),
    )
    image.save(path)


def make_records(root: Path, target_count: int):
    shapes = [
        (720, 1080),
        (1280, 720),
        (900, 900),
        (720, 1080),
        (1200, 800),
        (800, 1200),
        (1280, 720),
        (900, 1200),
        (1400, 780),
        (800, 800),
    ]
    counts = [3, 5, target_count, 3, 6, 4, 2, 5, 3, 4, 3, 5, 4, 2, 6, 4, 3, 5]
    scales = ["近景/头肩", "半身", "大半身", "全身"]
    angles = ["正脸", "左3/4", "右3/4", "左侧脸", "右侧脸"]
    records = []
    serial = 0
    for group_id, count in enumerate(counts, 1):
        for member in range(count):
            w, h = shapes[member % len(shapes)]
            path = root / f"group_{group_id:02d}_{member:02d}.png"
            make_image(path, (w, h), (serial + member) % 10)
            records.append(
                FakeRecord(
                    sample_id=f"g{group_id:02d}-{member:02d}",
                    path=path,
                    status="推荐" if member == 0 else "备选",
                    duplicate_group=group_id,
                    width=w,
                    height=h,
                    file_size=1_300_000 + serial * 17_000,
                    face_quality=0.86 - member * 0.025,
                    brisque=24.0 + member * 2.1,
                    blur=118.0 - member * 4.0,
                    person_scale=scales[member % len(scales)],
                    angle_class=angles[member % len(angles)],
                )
            )
            serial += 1
    return records


def pump(app, count=8):
    for _ in range(count):
        app.processEvents()


def select_group(dialog, group_id):
    for row in range(dialog.group_list.count()):
        item = dialog.group_list.item(row)
        if item.data(Qt.UserRole) == group_id:
            dialog.group_list.setCurrentRow(row)
            dialog.show_group(item)
            return row
    raise AssertionError(f"group {group_id} not found")


def build_dialog(root: Path, target_count: int):
    backend = FakeBackend(reviewed={1, 2})
    records = make_records(root, target_count)
    changed = []
    theme = FakeThemeController("light")
    dialog = DuplicateReviewDialog(
        backend,
        records,
        lambda regroup: changed.append(regroup),
        theme_controller=theme,
    )
    dialog._smoke_theme_controller = theme
    return dialog, backend, changed


def render_case(out_dir: Path, target_count: int, theme: str = "light"):
    with tempfile.TemporaryDirectory() as td:
        dialog, _backend, _changed = build_dialog(Path(td), target_count)
        if dialog._fluent is not None:
            dialog._smoke_theme_controller.set_preference(theme)
        dialog.show()
        app = QApplication.instance()
        pump(app)
        select_group(dialog, 3)
        pump(app)
        if hasattr(dialog.members, "reflow"):
            dialog.members.reflow()
        pump(app)

        assert dialog._fluent is not None
        assert dialog._smoke_theme_controller.resolved == theme
        dialog._smoke_theme_controller.set_preference(theme)
        pump(app)
        assert dialog._preferred_theme == theme

        # The header quick toggle must write through the shared theme contract,
        # then Settings can observe the same preference in the integrated app.
        before = dialog._smoke_theme_controller.resolved
        dialog.toggle_theme()
        pump(app)
        expected = "dark" if before == "light" else "light"
        assert dialog._smoke_theme_controller.preference == expected
        assert dialog._preferred_theme == expected
        dialog._smoke_theme_controller.set_preference(theme)
        pump(app)
        assert dialog._preferred_theme == theme

        assert dialog.top_close_button is not None
        assert dialog.close_button is not None
        assert dialog.main_splitter is not None
        bottom_height = dialog.main_splitter.sizes()[1]
        assert 190 <= bottom_height <= 225, bottom_height
        viewport_h = dialog.group_list.viewport().height()
        grid_h = dialog.group_list.gridSize().height()
        assert viewport_h <= grid_h + 2, (
            "default navigator must expose exactly one thumbnail row with no second-row sliver",
            viewport_h,
            grid_h,
            bottom_height,
        )

        # Expanding the lower splitter must release the one-row cap so the
        # navigator can grow into multiple rows instead of becoming dead space.
        sizes = dialog.main_splitter.sizes()
        dialog.main_splitter.setSizes([max(1, sizes[0] - 180), sizes[1] + 180])
        dialog._sync_group_strip_expansion()
        pump(app)
        assert dialog.group_list.maximumHeight() > 1000
        assert dialog.group_list.viewport().height() > grid_h + 2
        dialog.main_splitter.setSizes(sizes)
        dialog._sync_group_strip_expansion()
        pump(app)

        # Current-group actions must sit below the navigator, with the local
        # primary action at the far left, matching the Auto Crop action grammar.
        nav_pos = dialog.group_list.mapTo(dialog, QPoint(0, 0))
        primary_pos = dialog.selected_button.mapTo(dialog, QPoint(0, 0))
        best_pos = dialog.best_button.mapTo(dialog, QPoint(0, 0))
        assert primary_pos.y() > nav_pos.y(), (primary_pos, nav_pos)
        assert primary_pos.x() < best_pos.x(), (primary_pos, best_pos)

        # Completed and unfinished group tiles need different background roles
        # so omissions are scannable without reading every status label.
        done_bg = dialog.group_list.item(0).data(Qt.BackgroundRole)
        pending_bg = dialog.group_list.item(2).data(Qt.BackgroundRole)
        assert done_bg != pending_bg, (done_bg, pending_bg)

        path = out_dir / (
            f"duplicate_review_production_{target_count}_mixed_{theme}.png"
        )
        assert dialog.grab().save(str(path)), path
        dialog.close()
        pump(app)
        return path


def assert_auto_advance():
    with tempfile.TemporaryDirectory() as td:
        dialog, backend, _changed = build_dialog(Path(td), 4)
        dialog.show()
        app = QApplication.instance()
        pump(app)
        select_group(dialog, 3)
        pump(app)

        dialog.keep_checked()
        pump(app)
        assert dialog.current_group == 4, dialog.current_group
        assert 3 in backend.reviewed

        select_group(dialog, 18)
        pump(app)
        dialog.keep_checked()
        pump(app)
        # At the end, find an unfinished group by wrapping to the start.
        assert dialog.current_group == 4, dialog.current_group
        assert 18 in backend.reviewed

        # Regress the real user screenshot: 0 incomplete / all groups already
        # finished. Clicking Finish must still move to the next group so
        # reviewing an already-screened Luna dataset is not a dead end.
        backend.reviewed.update(backend.duplicate_group_ids(dialog.records))
        dialog.reload_groups(prefer=1)
        pump(app)
        assert dialog.current_group == 1
        assert all(
            backend.duplicate_group_reviewed(dialog.records, group_id)
            for group_id in backend.duplicate_group_ids(dialog.records)
        )
        dialog.keep_checked()
        pump(app)
        assert dialog.current_group == 2, dialog.current_group

        # Last group with everything finished wraps back to first.
        select_group(dialog, 18)
        pump(app)
        dialog.keep_checked()
        pump(app)
        assert dialog.current_group == 1, dialog.current_group

        dialog.close()
        pump(app)


def assert_badge_and_full_card_toggle():
    with tempfile.TemporaryDirectory() as td:
        dialog, backend, _changed = build_dialog(Path(td), 4)
        dialog.show()
        app = QApplication.instance()
        pump(app)
        select_group(dialog, 3)
        pump(app)
        assert dialog._fluent is not None
        assert isinstance(dialog.members.itemDelegate(), duplicate_review.DuplicateMemberDelegate)
        first, second = dialog.members.item(0), dialog.members.item(1)
        assert first.data(Qt.UserRole + 2) == "推荐", first.data(Qt.UserRole + 2)
        assert second.data(Qt.UserRole + 2) == "备选", second.data(Qt.UserRole + 2)
        assert not (second.flags() & Qt.ItemIsUserCheckable), "Tiny native checkbox should be suppressed"
        assert second.checkState() == Qt.Unchecked
        dialog.toggle_member_on_click(second)
        pump(app)
        assert second.checkState() == Qt.Checked
        assert second.data(Qt.UserRole + 2) == "推荐"
        dialog.toggle_member_on_click(second)
        pump(app)
        assert second.checkState() == Qt.Unchecked
        assert second.data(Qt.UserRole + 2) == "备选"
        # Double click opens source without accidentally marking it for reject.
        original = first.checkState()
        dialog.toggle_member_on_click(first)
        with patch.object(duplicate_review.os, "startfile", return_value=None):
            dialog.open_member(first)
        pump(app)
        assert first.checkState() == original, "Source preview changed review choice"
        backend.reviewed.add(3)
        dialog.reload_groups(prefer=3)
        pump(app)
        assert dialog.members.item(1).data(Qt.UserRole + 2) == "淘汰"
        # A real paint call verifies that the new overlay delegate runs in Qt.
        assert not dialog.members.viewport().grab().isNull()
        dialog.close()
        pump(app)


def assert_fallback_starts():
    original = duplicate_review._load_fluent
    duplicate_review._load_fluent = lambda: None
    try:
        with tempfile.TemporaryDirectory() as td:
            backend = FakeBackend(reviewed={1, 2})
            records = make_records(Path(td), 4)
            dialog = DuplicateReviewDialog(backend, records, lambda _regroup: None)
            assert dialog._fluent is None
            assert dialog.top_close_button is None
            dialog.close()
            QApplication.instance().processEvents()
    finally:
        duplicate_review._load_fluent = original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--render-count", type=int, default=6)
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    args = parser.parse_args()

    app = QApplication.instance() or QApplication([])

    font_path = os.environ.get("DUPLICATE_VISUAL_FONT")
    if font_path and Path(font_path).exists():
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))

    assert_auto_advance()
    assert_badge_and_full_card_toggle()
    assert_fallback_starts()
    print("duplicate auto-advance (unfinished, wrapped, all-done): PASS")
    print("duplicate opaque status badges and full-card click: PASS")
    print("duplicate no-Fluent fallback: PASS")

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        print(render_case(args.out, args.render_count, args.theme))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
