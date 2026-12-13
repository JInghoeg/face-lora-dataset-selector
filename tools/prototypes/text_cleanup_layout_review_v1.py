"""Visual-only real-Qt Text Cleanup layout candidate for v0.4.

No production src/ files are changed. The prototype keeps Text Cleanup as one
feature and reuses the production ImagePreview component while testing a less
crowded, image-first review layout before any production rewrite.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont, QFontDatabase, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    ComboBox,
    PrimaryPushButton,
    PushButton,
    SimpleCardWidget,
    StrongBodyLabel,
    Theme,
    TransparentPushButton,
    setTheme,
)

ROOT = Path(__file__).resolve().parents[2]
PREVIEW_FILE = ROOT / "src" / "ui" / "qt" / "image_preview.py"
SPEC = importlib.util.spec_from_file_location("text_cleanup_image_preview", PREVIEW_FILE)
preview_module = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(preview_module)
ImagePreview = preview_module.ImagePreview


class Filmstrip(QListWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("TextCleanupFilmstrip")
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListView.Static)
        self.setResizeMode(QListView.Adjust)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setIconSize(QSize(112, 82))
        self.setGridSize(QSize(150, 122))
        self.setFixedHeight(130)
        self.setSpacing(4)


class TextCleanupPrototype(QWidget):
    def __init__(self, root: Path):
        super().__init__()
        self.root = root
        self.setObjectName("TextCleanupPrototype")
        self.resize(1480, 900)
        setTheme(Theme.LIGHT)
        self.images = build_demo_images(root)
        self._build()
        self._populate_regions()
        self._populate_filmstrip()
        self._show_current(2)
        self._style()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = StrongBodyLabel("文字清理")
        title.setStyleSheet("font-size:22px;font-weight:700;")
        title_box.addWidget(title)
        subtitle = CaptionLabel("先复核图片与修复区域，再批量写入新目录；源图片保持不变。")
        subtitle.setStyleSheet("color:#697582;")
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)

        self.summary = CaptionLabel("6 张 · 有效检测 8 · 已选修复 5 · 人工修改 1")
        self.summary.setStyleSheet("color:#526575;")
        header.addWidget(self.summary)

        root.addLayout(header)

        context = SimpleCardWidget()
        ctx = QVBoxLayout(context)
        ctx.setContentsMargins(14, 10, 14, 10)
        ctx.setSpacing(6)
        for label, path in (
            ("输入", r"G:\LoRA\Kinian\source"),
            ("输出", r"G:\LoRA\Kinian\text-cleaned"),
        ):
            row = QHBoxLayout()
            key = StrongBodyLabel(label)
            key.setFixedWidth(42)
            row.addWidget(key)
            value = CaptionLabel(path)
            value.setStyleSheet("color:#526575;")
            row.addWidget(value, 1)
            if label == "输入":
                rescan = PushButton("重新扫描文字")
                rescan.setMinimumWidth(104)
                row.addWidget(rescan)
            change = TransparentPushButton("更改")
            change.setFixedWidth(66)
            row.addWidget(change)
            ctx.addLayout(row)
        root.addWidget(context)

        work = QSplitter(Qt.Horizontal)
        work.setObjectName("TextCleanupWork")
        work.setChildrenCollapsible(False)
        work.setHandleWidth(8)

        preview_card = SimpleCardWidget()
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(10, 10, 10, 10)
        preview_layout.setSpacing(7)

        preview_head = QHBoxLayout()
        self.current_name = StrongBodyLabel("sample_03.png")
        preview_head.addWidget(self.current_name)
        self.current_state = CaptionLabel("2 个区域 · 已选 2")
        self.current_state.setStyleSheet("color:#526575;")
        preview_head.addWidget(self.current_state)
        preview_head.addStretch(1)

        prev_image = TransparentPushButton("上一张")
        next_image = TransparentPushButton("下一张")
        preview_head.addWidget(prev_image)
        preview_head.addWidget(next_image)
        preview_layout.addLayout(preview_head)

        self.preview = ImagePreview()
        self.preview.setMinimumSize(700, 460)
        preview_layout.addWidget(self.preview, 1)

        legend = CaptionLabel("灰框＝有效检测 · 绿框＝已选修复 · 橙框＝人工修改")
        legend.setStyleSheet("color:#697582;")
        preview_layout.addWidget(legend)
        work.addWidget(preview_card)

        inspector = SimpleCardWidget()
        inspector.setMinimumWidth(340)
        inspector.setMaximumWidth(410)
        tools = QVBoxLayout(inspector)
        tools.setContentsMargins(14, 12, 14, 12)
        tools.setSpacing(10)

        tools.addWidget(StrongBodyLabel("当前图片"))

        self.regions = QListWidget()
        self.regions.setObjectName("TextCleanupRegions")
        self.regions.setMinimumHeight(128)
        tools.addWidget(self.regions)

        manual_actions = QHBoxLayout()
        self.manual = PushButton("手动补框")
        self.manual.setObjectName("ManualDrawButton")
        self.manual.setCheckable(True)
        self.manual.toggled.connect(self._set_manual_draw)
        manual_actions.addWidget(self.manual, 1)

        delete = TransparentPushButton("删除当前框")
        manual_actions.addWidget(delete)
        tools.addLayout(manual_actions)
        self.manual_state = CaptionLabel("")
        self.manual_state.setStyleSheet("color:#18794e;font-weight:700;")
        self.manual_state.hide()
        tools.addWidget(self.manual_state)

        repair_card = SimpleCardWidget()
        repair = QVBoxLayout(repair_card)
        repair.setContentsMargins(12, 10, 12, 10)
        repair.setSpacing(7)
        repair.addWidget(StrongBodyLabel("修复预览"))

        method_row = QHBoxLayout()
        method_row.addWidget(CaptionLabel("方式"))
        method = ComboBox()
        method.addItems(["AI 修复（MI-GAN）", "快速修复（TELEA）", "Navier-Stokes"])
        method.setCurrentText("AI 修复（MI-GAN）")
        method_row.addWidget(method, 1)
        repair.addLayout(method_row)

        params = CaptionLabel("Mask 扩张 3 · 修复半径 3")
        params.setStyleSheet("color:#697582;")
        repair.addWidget(params)

        preview_repair = PrimaryPushButton("预览当前修复")
        preview_repair.setMinimumHeight(40)
        repair.addWidget(preview_repair)
        tools.addWidget(repair_card)

        filter_card = SimpleCardWidget()
        fl = QVBoxLayout(filter_card)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(4)
        fl.addWidget(StrongBodyLabel("检测筛选"))
        filter_summary = CaptionLabel("最小高 6 · 最小面积 36 · 最低置信度 0.00")
        filter_summary.setWordWrap(True)
        filter_summary.setStyleSheet("color:#697582;")
        fl.addWidget(filter_summary)
        adjust = TransparentPushButton("调整筛选参数…")
        fl.addWidget(adjust, 0, Qt.AlignLeft)
        tools.addWidget(filter_card)

        tools.addStretch(1)
        work.addWidget(inspector)
        work.setSizes([1030, 370])
        root.addWidget(work, 1)

        queue_card = SimpleCardWidget()
        queue = QVBoxLayout(queue_card)
        queue.setContentsMargins(10, 8, 10, 8)
        queue.setSpacing(5)

        qhead = QHBoxLayout()
        qhead.addWidget(StrongBodyLabel("复核队列"))
        qhead.addWidget(CaptionLabel("6 张"))

        view = ComboBox()
        view.addItems(["全部图片", "仅需修复", "仅有文字", "仅人工修改"])
        view.setCurrentText("全部图片")
        qhead.addWidget(view)

        sort = ComboBox()
        sort.addItems(["优先待处理", "原始顺序", "检测数：多→少", "置信度：高→低", "文件名"])
        sort.setCurrentText("优先待处理")
        qhead.addWidget(sort)
        qhead.addStretch(1)

        prev_page = TransparentPushButton("上一页")
        page = CaptionLabel("第 1/1 页 · 1–6 / 6")
        next_page = TransparentPushButton("下一页")
        qhead.addWidget(prev_page)
        qhead.addWidget(page)
        qhead.addWidget(next_page)
        queue.addLayout(qhead)

        self.filmstrip = Filmstrip()
        queue.addWidget(self.filmstrip)

        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.batch = PrimaryPushButton("批量处理到新目录")
        self.batch.setMinimumHeight(42)
        self.batch.setMinimumWidth(180)
        actions.addWidget(self.batch)

        select = PushButton("本页全选建议")
        select.setMinimumHeight(40)
        actions.addWidget(select)

        clear = TransparentPushButton("清空本页")
        clear.setMinimumHeight(40)
        actions.addWidget(clear)

        actions.addStretch(1)
        queue.addLayout(actions)
        root.addWidget(queue_card)

    def _set_manual_draw(self, enabled):
        self.preview.set_draw_mode(bool(enabled))
        self.manual.setText("手动补框：开启" if enabled else "手动补框")
        self.manual_state.setText("绘制模式已开启 · 在图片内拖拽新建修复区域")
        self.manual_state.setVisible(bool(enabled))

    def _populate_regions(self):
        rows = [
            ("建议修复 · 区域 1", True),
            ("建议修复 · 区域 2", True),
        ]
        for text, checked in rows:
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.regions.addItem(item)

    def _populate_filmstrip(self):
        for index, path in enumerate(self.images):
            pix = QPixmap(str(path)).scaled(
                self.filmstrip.iconSize(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            detected = 0 if index == 4 else (2 if index in (1, 2, 5) else 1)
            selected = 2 if index in (2, 5) else (1 if index == 0 else 0)
            state = f"{selected}/{detected} 已选" if detected else "无检测"
            item = QListWidgetItem(QIcon(pix), f"{path.name}\n{state}")
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            item.setSizeHint(QSize(144, 116))
            self.filmstrip.addItem(item)
        self.filmstrip.setCurrentRow(2)

    def _show_current(self, index):
        path = self.images[index]
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        h, w = image.shape[:2]
        boxes = [
            [[int(w*.54), int(h*.70)], [int(w*.94), int(h*.70)], [int(w*.94), int(h*.80)], [int(w*.54), int(h*.80)]],
            [[int(w*.16), int(h*.83)], [int(w*.64), int(h*.83)], [int(w*.64), int(h*.90)], [int(w*.16), int(h*.90)]],
        ]
        self.preview.set_data(image, boxes, [True, True], [False, False])
        self.current_name.setText(path.name)
        self.current_state.setText("2 个区域 · 已选 2")

    def _style(self):
        self.setStyleSheet(
            "QWidget#TextCleanupPrototype{background:#f5f7fa;color:#1f2328;}"
            "QSplitter#TextCleanupWork::handle{background:rgba(0,0,0,0.04);}"
            "QListWidget#TextCleanupRegions{background:#ffffff;border:1px solid #dfe5eb;border-radius:8px;padding:4px;outline:none;}"
            "QListWidget#TextCleanupRegions::item{height:34px;padding:4px 6px;border-radius:6px;}"
            "QListWidget#TextCleanupRegions::item:selected{background:#e8f2fb;color:#0f6cbd;}"
            "QListWidget#TextCleanupFilmstrip{background:transparent;border:none;outline:none;}"
            "QListWidget#TextCleanupFilmstrip::item{border:1px solid #e0e5ea;border-radius:8px;padding:5px;margin:2px;background:#ffffff;}"
            "QListWidget#TextCleanupFilmstrip::item:hover{border:1px solid #9fc6e8;background:#fbfdff;}"
            "QListWidget#TextCleanupFilmstrip::item:selected{border:2px solid #55a3dc;background:#e8f2fb;color:#0f6cbd;font-weight:700;}"
            "QPushButton#ManualDrawButton:checked{background:#1f7a4e;color:white;border:2px solid #38b877;font-weight:700;}"
        )


def make_image(path: Path, size: tuple[int, int], seed: int):
    w, h = size
    image = Image.new("RGB", (w, h), (213 - seed * 5, 221 - seed * 3, 230))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, int(h * 0.68), w, h), fill=(75 + seed * 3, 91, 111))
    draw.ellipse((int(w*.36), int(h*.12), int(w*.64), int(h*.43)), fill=(229, 194, 174))
    draw.rounded_rectangle((int(w*.30), int(h*.41), int(w*.70), int(h*.92)), radius=24, fill=(79 + seed * 7, 105, 151))
    draw.rectangle((int(w*.54), int(h*.70), int(w*.94), int(h*.80)), fill=(246, 246, 246))
    draw.rectangle((int(w*.16), int(h*.83), int(w*.64), int(h*.90)), fill=(232, 232, 232))
    image.save(path)


def build_demo_images(root: Path):
    shapes = [(720,960),(960,720),(800,800),(700,980),(1000,700),(760,900)]
    result = []
    for index, size in enumerate(shapes):
        path = root / f"sample_{index+1:02d}.png"
        make_image(path, size, index)
        result.append(path)
    return result


def pump(app, count=8):
    for _ in range(count):
        app.processEvents()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    font_path = os.environ.get("TEXT_CLEANUP_PROTOTYPE_FONT")
    if font_path and Path(font_path).exists():
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))

    with tempfile.TemporaryDirectory() as td:
        widget = TextCleanupPrototype(Path(td))
        widget.show()
        pump(app, 12)

        normal = args.out / "text_cleanup_layout_candidate_review.png"
        assert widget.grab().save(str(normal)), normal
        print(normal)

        widget.manual.setChecked(True)
        pump(app)
        manual = args.out / "text_cleanup_layout_candidate_manual_draw.png"
        assert widget.grab().save(str(manual)), manual
        print(manual)

        widget.close()
        pump(app)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
