"""Real-Qt smoke for the accepted v0.4 Composite Split production UI."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.qt.composite_split_review import CompositeSplitReviewDialog
from ui.qt.modern_theme import ModernThemeController


@dataclass
class FakeRecord:
    sample_id: str
    path: Path
    composite_proposal: object
    status: str = "推荐"
    composite_scan_version: int = 2


class FakeBackend:
    composite_proposal_version = 2

    def make_composite_proposal(self, **kwargs):
        defaults = {
            "mode": "split_people",
            "output_boxes": [],
            "baseline_boxes": [],
            "manual_triggered": False,
            "decision": "pending",
            "detail": "",
        }
        defaults.update(kwargs)
        return SimpleNamespace(**defaults)


def proposal(boxes, *, decision="pending", manual=False, mode="split_people"):
    boxes = [list(box) for box in boxes]
    return SimpleNamespace(
        mode=mode,
        output_boxes=boxes,
        baseline_boxes=[list(box) for box in boxes],
        manual_triggered=manual,
        decision=decision,
        detail="",
    )


def make_image(path: Path, seed: int):
    image = Image.new("RGB", (1600, 1000), (226 - seed * 3, 224, 216))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 700, 1600, 1000), fill=(175, 184, 176))
    centers = (330, 800, 1260)
    colors = ((86, 128, 168), (168, 104, 114), (94, 150, 118))
    for index, cx in enumerate(centers):
        draw.ellipse(
            (cx - 72, 180, cx + 72, 324),
            fill=(239, 207 - index * 4, 188),
        )
        draw.rounded_rectangle(
            (cx - 105, 330, cx + 105, 760),
            radius=50,
            fill=colors[index],
        )
    image.save(path)


def records(root: Path):
    specs = [
        (
            "auto-pending",
            proposal(
                [(140, 160, 610, 920), (860, 160, 1420, 930)],
                decision="pending",
            ),
        ),
        (
            "manual-pending",
            proposal(
                [
                    (120, 160, 520, 940),
                    (590, 150, 1010, 930),
                    (1080, 165, 1470, 940),
                ],
                decision="pending",
                manual=True,
            ),
        ),
        (
            "accepted",
            proposal([(240, 150, 1350, 930)], decision="accepted", mode="group_crop"),
        ),
        (
            "rejected",
            proposal([(200, 150, 1380, 930)], decision="rejected", mode="group_crop"),
        ),
        (
            "manual-zero",
            proposal([], decision="pending", manual=True),
        ),
    ]
    result = []
    for index, (sample_id, value) in enumerate(specs, 1):
        path = root / f"{sample_id}.png"
        make_image(path, index)
        result.append(FakeRecord(sample_id, path, value))
    return result


def pump(app, count=8):
    for _ in range(count):
        app.processEvents()


def build_dialog(root: Path):
    backend = FakeBackend()
    rs = records(root)
    changed = []
    materialized = []

    def redetect(record):
        return proposal(
            [
                (130, 160, 510, 930),
                (600, 150, 1000, 925),
                (1090, 170, 1460, 930),
            ],
            manual=True,
        )

    theme = ModernThemeController("light")
    dialog = CompositeSplitReviewDialog(
        backend,
        rs,
        lambda: changed.append("changed"),
        lambda record, keep: materialized.append((record.sample_id, list(keep))) or True,
        root / "thumbs",
        focus_record=rs[1],
        redetect_current=redetect,
        theme_controller=theme,
    )
    dialog._smoke_theme_controller = theme
    return dialog, rs, changed, materialized


def assert_overlap_gestures():
    """Exercise the viewport filter, live handles and output cards together."""
    with tempfile.TemporaryDirectory() as td:
        dialog, rs, changes, _ = build_dialog(Path(td))
        app = QApplication.instance()
        dialog.show()
        preview = dialog.roi_preview
        viewport = preview.canvas.viewport()
        record = rs[1]
        model = record.composite_proposal
        switches = []
        preview.boxSelected.connect(switches.append)

        def load(boxes, active):
            model.output_boxes = [list(b) for b in boxes]
            model.baseline_boxes = [list(b) for b in boxes]
            dialog.show_row(1)
            dialog.select_box(active)
            pump(app)
            switches.clear()
            changes.clear()

        def point(x, y):
            scene = preview.view.mapViewToScene(QPointF(x, y))
            return preview.canvas.mapFromScene(scene)

        def drag(start, delta):
            QTest.mouseMove(viewport, start)
            QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, start)
            QTest.mouseMove(viewport, start + delta / 2, 20)
            QTest.mouseMove(viewport, start + delta, 20)
            QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, start + delta)
            pump(app)

        def resize(index, offset, delta, active):
            before = [b[:] for b in model.output_boxes]
            other = 1 - active
            other_card = dialog.outputs.item(other)
            handle = preview.roi.getHandles()[index]
            start = preview.canvas.mapFromScene(handle.scenePos()) + offset
            n = len(changes)
            drag(start, delta)
            assert not switches, (index, switches)
            assert dialog.selected_box == dialog.outputs.currentRow() == active
            assert model.output_boxes[other] == before[other]
            assert len(model.output_boxes) == 2
            assert preview.boxes == model.output_boxes
            assert model.output_boxes[active] == preview.box()
            assert len(changes) == n + 1
            assert dialog.outputs.item(other) is other_card
            # Resize only the sides owned by this handle. A move is not a pass.
            x, y = offset.x(), offset.y()
            sides = (x < 0, y < 0, x > 0, y > 0)
            for i, (old, new) in enumerate(zip(before[active], preview.box())):
                if sides[i]:
                    assert new < old if i < 2 else new > old, (index, old, new)
                else:
                    assert new == old, (index, old, new)

        inner = [400, 300, 920, 700]
        outer = [140, 110, 1300, 910]
        load([inner, outer], 0)
        # Hit the OUTER half of all four corners and all four edge grips.
        for i, (dx, dy) in enumerate((
            (-1, -1), (0, -1), (1, -1), (-1, 0),
            (1, 0), (-1, 1), (0, 1), (1, 1),
        )):
            resize(i, QPoint(dx, dy) * 2, QPoint(dx, dy) * 12, 0)
        assert model.baseline_boxes == [inner, outer]
        dialog.reset_current_box()
        assert model.output_boxes == [inner, outer]

        # A hollow grip is a one-gesture resize target, including when the
        # entire inactive box is inside the selected one. Start on the outer
        # half so an edge-only or containment-only implementation fails.
        for i, (dx, dy) in enumerate((
            (-1, -1), (0, -1), (1, -1), (-1, 0),
            (1, 0), (-1, 1), (0, 1), (1, 1),
        )):
            load([outer, inner], 0)
            x = (400, 660, 920)[dx + 1]
            y = (300, 500, 700)[dy + 1]
            start = point(x, y) + QPoint(dx, dy) * 3
            drag(start, QPoint(dx, dy) * 14)
            assert switches == [1], (i, switches)
            assert dialog.selected_box == dialog.outputs.currentRow() == 1
            assert model.output_boxes[0] == outer
            assert preview.boxes == model.output_boxes
            assert len(changes) == 1 and len(model.output_boxes) == 2
            for old, new, direction in zip(inner, preview.box(), (
                min(dx, 0), min(dy, 0), max(dx, 0), max(dy, 0)
            )):
                if direction:
                    assert (new - old) * direction > 0, (i, old, new)
                else:
                    assert new == old

        # A click alone only activates. Both coincident grips must then
        # resolve to the current selection even if its index is higher.
        load([outer, inner], 0)
        QTest.mouseMove(viewport, point(920, 500))
        pump(app)
        assert not switches and dialog.selected_box == 0
        assert viewport.cursor().shape() == Qt.SizeHorCursor
        QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, point(920, 500))
        pump(app)
        assert switches == [1] and not changes
        assert model.output_boxes == [outer, inner]
        load([inner, inner], 1)
        resize(4, QPoint(2, 0), QPoint(20, 0), 1)

        # Drag from the padded margin, beyond the source, back into the
        # image. A stationary grip click must not modify the proposal.
        load([[0, 120, 910, 680], outer], 0)
        QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, point(0, 400))
        assert not changes and not switches
        drag(point(0, 400) - QPoint(2, 0), QPoint(24, 0))
        assert model.output_boxes[0][0] > 0
        assert model.output_boxes[1] == outer and not switches
        assert len(changes) == 1

        # Reverse the stacking order, cross a coincident edge, then grab
        # again at the new position without clicking a card to refresh it.
        neighbor = [918, 240, 1360, 860]
        load([neighbor, inner], 1)
        dialog.outputs.item(1).setCheckState(Qt.Unchecked)
        resize(4, QPoint(2, 0), QPoint(35, 0), 1)
        resize(4, QPoint(2, 0), QPoint(20, 0), 1)
        assert dialog.outputs.item(1).checkState() == Qt.Unchecked
        assert dialog.output_keep[record.sample_id] == [True, False]
        QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, point(1358, 500))
        pump(app)
        assert switches == [0]
        assert dialog.selected_box == dialog.outputs.currentRow() == 0
        # A visible nested outline remains selectable, and an empty drag
        # must still create exactly one new box.
        load([outer, inner], 0)
        QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, point(402, 500))
        pump(app)
        assert switches == [1] and dialog.selected_box == 1
        drag(point(1360, 300), point(1530, 560) - point(1360, 300))
        assert len(model.output_boxes) == 3 and dialog.selected_box == 2
        dialog.close()
        pump(app)


def assert_core_interactions():
    with tempfile.TemporaryDirectory() as td:
        dialog, rs, changed, _materialized = build_dialog(Path(td))
        app = QApplication.instance()
        dialog.show()
        pump(app)

        assert dialog.current == 1
        assert dialog._smoke_theme_controller.preference == "light"
        dialog.toggle_theme()
        pump(app)
        assert dialog._smoke_theme_controller.preference == "dark"
        assert dialog._preferred_theme == "dark"
        dialog._smoke_theme_controller.set_preference("light")
        pump(app)
        assert dialog._preferred_theme == "light"
        assert dialog.redetect_button.isVisible()
        assert dialog.reset_button.isVisible() and dialog.reset_button.isEnabled()
        assert dialog.delete_button.isVisible() and dialog.delete_button.isEnabled()
        assert dialog.outputs.count() == 3

        # Right output card -> current box.
        dialog.select_box(1)
        pump(app)
        assert dialog.selected_box == 1
        assert dialog.outputs.currentRow() == 1

        # HUMAN-QA regression: the selected ROI and its handles stay above
        # overlapping outlines and own a press on the selected edge. A clearly
        # exposed edge of another box must still remain selectable.
        preview = dialog.roi_preview
        assert preview._other_outlines
        for layer in preview._active_marks:
            assert len(layer.points()) == 8 and layer.opts["symbol"] == "s"
            assert layer.opts["brush"].color().alpha() > 0
        for layer in preview._inactive_marks:
            assert len(layer.points()) == 16 and layer.opts["symbol"] == "o"
            assert layer.opts["brush"].style() == Qt.NoBrush
            assert layer.zValue() < preview._active_marks[0].zValue()
        assert all(
            preview.roi.zValue() > outline.zValue()
            for outline in preview._other_outlines
        )
        preview.boxes = [
            [100, 100, 520, 520],
            [518, 280, 760, 720],
        ]
        preview.selected_index = 0
        assert preview._hit_box_target(519, 400, 8.0) == ("native", 0)
        preview.boxes = [
            [100, 100, 520, 520],
            [300, 280, 760, 720],
        ]
        assert preview._hit_box_target(301, 400, 8.0) == ("select", 1)
        assert preview._hit_box_target(380, 380, 8.0) == ("native", 0)
        preview.selected_index = -1
        preview.boxes = [
            [100, 100, 800, 800],
            [250, 250, 500, 500],
        ]
        assert preview._hit_box_target(350, 350, 8.0) == ("select", 1)
        # Restore production state before the remaining edit tests.
        dialog.select_box(1)
        pump(app)

        # Reset only the selected box to its own baseline.
        p = rs[1].composite_proposal
        box1 = tuple(p.output_boxes[0])
        box2_baseline = tuple(p.baseline_boxes[1])
        box3 = tuple(p.output_boxes[2])
        p.output_boxes[1] = [30, 30, 260, 260]
        dialog.reset_current_box()
        pump(app)
        assert tuple(p.output_boxes[0]) == box1
        assert tuple(p.output_boxes[1]) == box2_baseline
        assert tuple(p.output_boxes[2]) == box3

        # Delete only the current box/output.
        dialog.delete_current_box()
        pump(app)
        assert len(p.output_boxes) == 2
        assert tuple(p.output_boxes[0]) == box1
        assert tuple(p.output_boxes[1]) == box3
        assert dialog.outputs.count() == 2

        # Automatic candidates share direct-create/reset/delete behavior.
        dialog.items.setCurrentRow(0)
        dialog.show_row(0)
        pump(app)
        assert not dialog.redetect_button.isVisible()
        auto = rs[0].composite_proposal
        before = len(auto.output_boxes)
        dialog.roi_preview.boxCreated.emit([40, 40, 300, 280])
        pump(app)
        assert len(auto.output_boxes) == before + 1
        assert dialog.outputs.count() == before + 1
        assert dialog.reset_button.isEnabled()
        assert dialog.delete_button.isEnabled()

        # Zero-box manual recovery: all three tools coexist; reset/delete disabled.
        dialog.items.setCurrentRow(4)
        dialog.show_row(4)
        pump(app)
        assert dialog.redetect_button.isVisible()
        assert dialog.reset_button.isVisible() and not dialog.reset_button.isEnabled()
        assert dialog.delete_button.isVisible() and not dialog.delete_button.isEnabled()
        assert not dialog.accept_button.isEnabled()
        assert all(len(layer.points()) == 0
                   for layer in preview._active_marks + preview._inactive_marks)
        assert dialog.outputs.count() == 0

        dialog.redetect_current()
        pump(app)
        assert len(rs[4].composite_proposal.output_boxes) == 3
        assert dialog.redetect_button.isVisible()
        assert dialog.reset_button.isEnabled()
        assert dialog.delete_button.isEnabled()
        assert dialog.accept_button.isEnabled()

        # Candidate navigation is three-state, with selection separate from state.
        colors = {}
        for row in (1, 2, 3):
            item = dialog.items.item(row)
            colors[item.data(Qt.UserRole + 1)] = item.data(Qt.BackgroundRole).name()
        assert len(set(colors.values())) == 3, colors

        # Default one row, expand upward on splitter drag.
        compact_h = dialog.items.viewport().height()
        grid_h = dialog.items.gridSize().height()
        assert compact_h <= grid_h + 4, (compact_h, grid_h)
        sizes = dialog.main_splitter.sizes()
        dialog.main_splitter.setSizes([max(1, sizes[0] - 180), sizes[1] + 180])
        dialog._sync_candidate_expansion()
        pump(app)
        assert dialog.items.maximumHeight() > 1000

        assert changed
        dialog.close()
        pump(app)


def render(out_dir: Path, theme: str):
    with tempfile.TemporaryDirectory() as td:
        dialog, _rs, _changed, _materialized = build_dialog(Path(td))
        app = QApplication.instance()
        dialog.apply_theme(theme)
        dialog.show()
        pump(app)
        dialog.items.setCurrentRow(1)
        dialog.show_row(1)
        pump(app)
        path = out_dir / f"composite_review_production_manual_{theme}.png"
        assert dialog.grab().save(str(path)), path
        dialog.close()
        pump(app)
        return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    args = parser.parse_args()

    app = QApplication.instance() or QApplication([])

    font_path = os.environ.get("COMPOSITE_VISUAL_FONT")
    if font_path and Path(font_path).exists():
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))

    assert_overlap_gestures()
    assert_core_interactions()
    print("Composite production interactions: PASS")

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        print(render(args.out, args.theme))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
