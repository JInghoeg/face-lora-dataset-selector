"""Qt presentation for the Text Cleanup feature.

Model/runtime, persistence, repair and filesystem behavior stay behind
SelectorApplication. This module owns only Qt interaction/presentation and thin
worker adapters.
"""
from __future__ import annotations

import math
import traceback
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QThread, Qt, Signal, QSize, QTimer

from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .image_preview import ImagePreview
from .thumbnail import ThumbnailWorker


def _path_key(path):
    return str(Path(path).resolve()).casefold()


def _combo_value(combo):
    value = combo.currentData()
    return combo.currentText() if value is None else value


def _set_combo_value(combo, value):
    index = combo.findData(value)
    if index < 0:
        index = combo.findText(value)
    if index >= 0:
        combo.setCurrentIndex(index)


def _load_fluent():
    """Load the same optional Fluent surface used by accepted v0.4 review UIs."""
    try:
        from qfluentwidgets import (
            CaptionLabel,
            PrimaryPushButton,
            PushButton,
            SimpleCardWidget,
            StrongBodyLabel,
            TransparentPushButton,
        )
    except ImportError:
        return None
    return {
        "CaptionLabel": CaptionLabel,
        "PrimaryPushButton": PrimaryPushButton,
        "PushButton": PushButton,
        "SimpleCardWidget": SimpleCardWidget,
        "StrongBodyLabel": StrongBodyLabel,
        "TransparentPushButton": TransparentPushButton,
    }


class TextScan(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, backend, folder, cached, cancellation_exception=None):
        super().__init__()
        self.backend = backend
        self.folder = folder
        self.cached = cached
        self.cancellation_exception = cancellation_exception

    def run(self):
        try:
            records = self.backend.scan_text_cleanup(
                self.folder,
                cached=self.cached,
                progress=self.progress.emit,
                cancelled=lambda: QThread.currentThread().isInterruptionRequested(),
            )
            self.finished.emit(records)
        except Exception as exc:
            if (
                self.cancellation_exception is not None
                and isinstance(exc, self.cancellation_exception)
            ):
                self.cancelled.emit()
            else:
                self.failed.emit(traceback.format_exc())


class TextCleanupBatchWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        backend,
        folder,
        output,
        records,
        method,
        expand,
        radius,
        cancellation_exception=None,
    ):
        super().__init__()
        self.backend = backend
        self.folder = folder
        self.output = output
        self.records = list(records)
        self.method = method
        self.expand = expand
        self.radius = radius
        self.cancellation_exception = cancellation_exception

    def run(self):
        try:
            result = self.backend.batch_text_cleanup(
                folder=self.folder,
                output=self.output,
                records=self.records,
                method=self.method,
                expand=self.expand,
                radius=self.radius,
                progress=self.progress.emit,
                cancelled=lambda: QThread.currentThread().isInterruptionRequested(),
            )
            self.finished.emit(result)
        except Exception as exc:
            if (
                self.cancellation_exception is not None
                and isinstance(exc, self.cancellation_exception)
            ):
                self.cancelled.emit()
            else:
                self.failed.emit(traceback.format_exc())


class SubtitleTab(QWidget):
    PAGE_SIZE = 80

    def __init__(
        self,
        backend,
        app_dir,
        thumbnail_cache,
        cancellation_exception=None,
        theme_controller=None,
    ):
        super().__init__()
        self.backend = backend
        self.cancellation_exception = cancellation_exception
        self.app_dir = Path(app_dir)
        self.thumbnail_cache = Path(thumbnail_cache)
        self.folder = None
        self.output = None
        self.records = []
        self.current = -1
        self.thread = None
        self.worker = None
        self.page = 0
        self.visible = []
        self.thumb_memory = OrderedDict()
        self.thumb_threads = []
        self.thumb_token = 0
        self.item_by_record = {}
        self._fluent = _load_fluent()
        self.theme_controller = theme_controller
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save)
        self.ui()
        if self.theme_controller is not None:
            self.theme_controller.resolved_changed.connect(self.apply_theme)
            self.apply_theme(self.theme_controller.resolved)
        self.restore()

    @staticmethod
    def _tr(source):
        return QCoreApplication.translate("TextCleanupTab", source)

    def _retranslate_combo(self, combo, items, default_value):
        current = _combo_value(combo) if combo.count() else default_value
        combo.blockSignals(True)
        combo.clear()
        for source, value in items:
            combo.addItem(self._tr(source), value)
        _set_combo_value(combo, current if current not in (None, "") else default_value)
        combo.blockSignals(False)

    def _card(self, object_name):
        if self._fluent:
            card = self._fluent["SimpleCardWidget"]()
        else:
            card = QFrame()
            card.setFrameShape(QFrame.StyledPanel)
        card.setObjectName(object_name)
        return card

    def _strong_label(self, text=""):
        if self._fluent:
            return self._fluent["StrongBodyLabel"](text)
        label = QLabel(text)
        label.setStyleSheet("font-weight:600;")
        return label

    def _caption_label(self, text=""):
        if self._fluent:
            return self._fluent["CaptionLabel"](text)
        return QLabel(text)

    def _button(self, role="normal"):
        if self._fluent:
            key = {
                "primary": "PrimaryPushButton",
                "weak": "TransparentPushButton",
            }.get(role, "PushButton")
            return self._fluent[key]("")
        button = QPushButton()
        if role == "primary":
            button.setProperty("primaryAction", True)
        elif role == "weak":
            button.setProperty("weakAction", True)
        return button

    def retranslate(self):
        self.title_label.setText(self._tr("文字清理"))
        self.subtitle_label.setText(
            self._tr("先复核图片与修复区域，再批量写入新目录；源图片保持不变。")
        )
        self.input_key.setText(self._tr("输入"))
        self.output_key.setText(self._tr("输出"))
        self.pick_input_btn.setText(self._tr("更改"))
        self.pick_output_btn.setText(self._tr("更改"))
        if not self.folder:
            self.input.setText(self._tr("未选择输入目录"))
        if not self.output:
            self.output_label.setText(self._tr("未选择输出目录"))
        self.scan.setText(self._tr("重新扫描文字"))
        self.cancel_scan_btn.setText(self._tr("取消扫描"))
        self.cancel_batch_btn.setText(self._tr("取消批量处理"))
        self.current_image_label.setText(self._tr("当前图片"))
        self.repair_title.setText(self._tr("修复预览"))
        self.filter_title.setText(self._tr("检测筛选"))
        self.queue_title.setText(self._tr("复核队列"))
        self.update_add_button_text()
        self.add.setToolTip(
            self._tr("开启后在右侧大图上拖动鼠标绘制修复框；再次点击退出绘制。")
        )
        self.delete_btn.setText(self._tr("删除当前框"))
        self.method_label.setText(self._tr("方式"))
        self._retranslate_combo(
            self.method,
            [
                ("AI 修复（MI-GAN）", "AI 修复（MI-GAN）"),
                ("快速修复（TELEA）", "快速修复（TELEA）"),
                ("Navier-Stokes", "Navier-Stokes"),
            ],
            "AI 修复（MI-GAN）",
        )
        self.expand.setPrefix(self._tr("Mask 扩张 "))
        self.radius.setPrefix(self._tr("修复半径 "))
        self.preview_btn.setText(self._tr("预览当前修复"))
        self.batch_btn.setText(self._tr("批量处理到新目录"))
        self.view_label.setText(self._tr("查看"))
        self._retranslate_combo(
            self.view,
            [
                ("全部图片", "全部图片"),
                ("仅显示需要修复", "仅显示需要修复"),
                ("仅显示有文字", "仅显示有文字"),
                ("仅显示人工修改", "仅显示人工修改"),
            ],
            "全部图片",
        )
        self.sort_label.setText(self._tr("排序"))
        self._retranslate_combo(
            self.sort,
            [
                ("优先待处理", "优先待处理"),
                ("原始顺序", "原始顺序"),
                ("有效检测数量：多→少", "有效检测数量：多→少"),
                ("最高置信度：高→低", "最高置信度：高→低"),
                ("文件名：A→Z", "文件名：A→Z"),
            ],
            "优先待处理",
        )
        self.select_suggested_btn.setText(self._tr("本页全选建议"))
        self.clear_page_btn.setText(self._tr("清空本页"))
        self.min_height.setPrefix(self._tr("最小高 "))
        self.min_area.setPrefix(self._tr("最小面积 "))
        self.min_conf.setPrefix(self._tr("最低置信度 "))
        self.legend.setText(
            self._tr("灰色＝有效检测；绿色＝已选修复；橙色＝人工修改。勾选仅控制修复。")
        )
        self.prev_image.setText(self._tr("上一张"))
        self.next_image.setText(self._tr("下一张"))
        self.prev_page.setText(self._tr("上一页"))
        self.next_page.setText(self._tr("下一页"))
        self.update_filter_toggle_text()
        self.update_filter_summary()
        if self.records:
            self.refresh(False)
        else:
            self.page_label.setText(self._tr("第 0/0 页 · 第 0–0 / 0 张"))
            self.current_name.setText(self._tr("未选择图片"))
            self.current_state.setText("")
            self.update_summary()

    def changeEvent(self, event):
        if event.type() == QEvent.LanguageChange and hasattr(self, "pick_input_btn"):
            self.retranslate()
        super().changeEvent(event)

    def update_add_button_text(self):
        enabled = self.add.isChecked()
        self.add.setText(
            self._tr("手动补框：开启") if enabled
            else self._tr("手动补框")
        )
        if hasattr(self, "manual_state"):
            self.manual_state.setText(
                self._tr("绘制模式已开启 · 在图片内拖拽新建修复区域")
            )
            self.manual_state.setVisible(enabled)

    def ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        self.setObjectName("TextCleanupTab")
        self.setAttribute(Qt.WA_StyledBackground, True)

        # Header: status only. Dataset-scope actions stay with the review queue
        # so Text Cleanup follows the accepted Auto Crop / Composite grammar.
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.title_label = self._strong_label()
        self.title_label.setStyleSheet("font-size:22px;font-weight:700;")
        title_box.addWidget(self.title_label)
        self.subtitle_label = self._caption_label()
        self.subtitle_label.setStyleSheet("color:#697582;")
        title_box.addWidget(self.subtitle_label)
        header.addLayout(title_box)
        header.addStretch(1)
        self.summary = self._caption_label()
        self.summary.setStyleSheet("color:#526575;")
        header.addWidget(self.summary)
        layout.addLayout(header)

        # Input/output context: low-frequency path changes do not compete with
        # the image review canvas. Rescan stays beside the source path.
        self.context_card = self._card("TextCleanupContextCard")
        paths = QGridLayout(self.context_card)
        paths.setContentsMargins(14, 10, 14, 10)
        paths.setHorizontalSpacing(10)
        paths.setVerticalSpacing(7)
        self.input_key = self._strong_label()
        self.output_key = self._strong_label()
        self.input_key.setFixedWidth(48)
        self.output_key.setFixedWidth(48)
        self.input = self._caption_label()
        self.output_label = self._caption_label()
        self.input.setStyleSheet("color:#526575;")
        self.output_label.setStyleSheet("color:#526575;")
        self.pick_input_btn = self._button("weak")
        self.pick_output_btn = self._button("weak")
        self.scan = self._button("normal")
        self.cancel_scan_btn = self._button("weak")
        self.pick_input_btn.clicked.connect(self.pick_input)
        self.pick_output_btn.clicked.connect(self.pick_output)
        self.scan.clicked.connect(self.start_scan)
        self.cancel_scan_btn.clicked.connect(self.cancel_scan)
        self.cancel_scan_btn.hide()
        paths.addWidget(self.input_key, 0, 0)
        paths.addWidget(self.input, 0, 1)
        paths.addWidget(self.scan, 0, 2)
        paths.addWidget(self.cancel_scan_btn, 0, 3)
        paths.addWidget(self.pick_input_btn, 0, 4)
        paths.addWidget(self.output_key, 1, 0)
        paths.addWidget(self.output_label, 1, 1, 1, 3)
        paths.addWidget(self.pick_output_btn, 1, 4)
        layout.addWidget(self.context_card)

        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.hide()
        layout.addWidget(self.bar)

        # Main image-first workspace.
        self.work_splitter = QSplitter(Qt.Horizontal)
        self.work_splitter.setObjectName("TextCleanupWork")
        self.work_splitter.setChildrenCollapsible(False)
        self.work_splitter.setHandleWidth(8)

        self.preview_card = self._card("TextCleanupPreviewCard")
        preview_layout = QVBoxLayout(self.preview_card)
        preview_layout.setContentsMargins(10, 10, 10, 10)
        preview_layout.setSpacing(7)

        preview_head = QHBoxLayout()
        self.current_name = self._strong_label()
        preview_head.addWidget(self.current_name)
        self.current_state = self._caption_label()
        self.current_state.setStyleSheet("color:#526575;")
        preview_head.addWidget(self.current_state)
        preview_head.addStretch(1)
        self.prev_image = self._button("weak")
        self.prev_image.clicked.connect(lambda: self.move_image(-1))
        self.next_image = self._button("weak")
        self.next_image.clicked.connect(lambda: self.move_image(1))
        preview_head.addWidget(self.prev_image)
        preview_head.addWidget(self.next_image)
        preview_layout.addLayout(preview_head)

        self.preview = ImagePreview()
        self.preview.setMinimumSize(620, 420)
        self.preview.drawn.connect(self.new_box)
        preview_layout.addWidget(self.preview, 1)
        self.legend = self._caption_label()
        self.legend.setStyleSheet("color:#697582;")
        preview_layout.addWidget(self.legend)
        self.work_splitter.addWidget(self.preview_card)

        # Current-image inspector. Local edit/preview actions remain here.
        self.inspector_card = self._card("TextCleanupInspectorCard")
        self.inspector_card.setMinimumWidth(330)
        self.inspector_card.setMaximumWidth(430)
        tools = QVBoxLayout(self.inspector_card)
        tools.setContentsMargins(14, 12, 14, 12)
        tools.setSpacing(10)

        self.current_image_label = self._strong_label()
        tools.addWidget(self.current_image_label)

        self.boxes = QListWidget()
        self.boxes.setObjectName("TextCleanupRegions")
        self.boxes.setMinimumHeight(126)
        self.boxes.itemChanged.connect(self.checked)
        tools.addWidget(self.boxes)

        manual_actions = QHBoxLayout()
        self.add = self._button("normal")
        self.add.setObjectName("TextCleanupManualDraw")
        self.add.setCheckable(True)
        self.add.toggled.connect(self.change_manual_draw_mode)
        manual_actions.addWidget(self.add, 1)
        self.delete_btn = self._button("weak")
        self.delete_btn.clicked.connect(self.delete)
        manual_actions.addWidget(self.delete_btn)
        tools.addLayout(manual_actions)
        self.manual_state = self._caption_label()
        self.manual_state.setStyleSheet("color:#18794e;font-weight:700;")
        self.manual_state.hide()
        tools.addWidget(self.manual_state)

        self.repair_card = self._card("TextCleanupRepairCard")
        repair = QVBoxLayout(self.repair_card)
        repair.setContentsMargins(12, 10, 12, 10)
        repair.setSpacing(7)
        self.repair_title = self._strong_label()
        repair.addWidget(self.repair_title)
        method_row = QHBoxLayout()
        self.method_label = self._caption_label()
        method_row.addWidget(self.method_label)
        self.method = QComboBox()
        method_row.addWidget(self.method, 1)
        repair.addLayout(method_row)

        params = QHBoxLayout()
        self.expand = QSpinBox()
        self.expand.setRange(0, 40)
        self.expand.setValue(5)
        self.radius = QSpinBox()
        self.radius.setRange(1, 30)
        self.radius.setValue(4)
        params.addWidget(self.expand)
        params.addWidget(self.radius)
        repair.addLayout(params)

        self.preview_btn = self._button("primary")
        self.preview_btn.setMinimumHeight(40)
        self.preview_btn.clicked.connect(self.preview_repair)
        repair.addWidget(self.preview_btn)
        tools.addWidget(self.repair_card)

        self.filter_card = self._card("TextCleanupFilterCard")
        filter_layout = QVBoxLayout(self.filter_card)
        filter_layout.setContentsMargins(12, 10, 12, 10)
        filter_layout.setSpacing(5)
        self.filter_title = self._strong_label()
        filter_layout.addWidget(self.filter_title)
        self.filter_summary = self._caption_label()
        self.filter_summary.setStyleSheet("color:#697582;")
        self.filter_summary.setWordWrap(True)
        filter_layout.addWidget(self.filter_summary)
        self.filter_toggle_btn = self._button("weak")
        self.filter_toggle_btn.clicked.connect(self.toggle_filter_controls)
        filter_layout.addWidget(self.filter_toggle_btn, 0, Qt.AlignLeft)

        self.filter_controls = QWidget()
        filter_controls_layout = QVBoxLayout(self.filter_controls)
        filter_controls_layout.setContentsMargins(0, 2, 0, 0)
        filter_controls_layout.setSpacing(5)
        self.min_height = QSpinBox()
        self.min_height.setRange(2, 80)
        self.min_height.setValue(6)
        self.min_area = QSpinBox()
        self.min_area.setRange(4, 5000)
        self.min_area.setValue(36)
        self.min_conf = QDoubleSpinBox()
        self.min_conf.setRange(0, 0.99)
        self.min_conf.setSingleStep(0.05)
        self.min_conf.setValue(0.0)
        for widget in (self.min_height, self.min_area, self.min_conf):
            filter_controls_layout.addWidget(widget)
            widget.valueChanged.connect(self.filter_changed)
            widget.valueChanged.connect(self.update_filter_summary)
        self._filter_controls_expanded = False
        self.filter_controls.hide()
        filter_layout.addWidget(self.filter_controls)
        tools.addWidget(self.filter_card)
        tools.addStretch(1)
        self.work_splitter.addWidget(self.inspector_card)
        self.work_splitter.setStretchFactor(0, 1)
        self.work_splitter.setStretchFactor(1, 0)
        self.work_splitter.setSizes([980, 390])
        layout.addWidget(self.work_splitter, 1)

        # Bottom review Filmstrip. It owns filters, sort/page state and all
        # dataset/page-scope actions, matching accepted review-page structure.
        self.queue_card = self._card("TextCleanupQueueCard")
        queue = QVBoxLayout(self.queue_card)
        queue.setContentsMargins(10, 8, 10, 8)
        queue.setSpacing(5)

        review_nav = QHBoxLayout()
        self.queue_title = self._strong_label()
        review_nav.addWidget(self.queue_title)
        self.view_label = self._caption_label()
        review_nav.addWidget(self.view_label)
        self.view = QComboBox()
        self.view.currentIndexChanged.connect(self.filter_changed)
        review_nav.addWidget(self.view)
        self.sort_label = self._caption_label()
        review_nav.addWidget(self.sort_label)
        self.sort = QComboBox()
        self.sort.currentIndexChanged.connect(self.filter_changed)
        review_nav.addWidget(self.sort)
        review_nav.addStretch(1)
        self.prev_page = self._button("weak")
        self.prev_page.clicked.connect(lambda: self.change_page(-1))
        self.page_label = self._caption_label()
        self.next_page = self._button("weak")
        self.next_page.clicked.connect(lambda: self.change_page(1))
        review_nav.addWidget(self.prev_page)
        review_nav.addWidget(self.page_label)
        review_nav.addWidget(self.next_page)
        queue.addLayout(review_nav)

        self.list = QListWidget()
        self.list.setObjectName("TextCleanupFilmstrip")
        self.list.setViewMode(QListView.IconMode)
        self.list.setFlow(QListView.LeftToRight)
        self.list.setWrapping(False)
        self.list.setMovement(QListView.Static)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setIconSize(QSize(112, 82))
        self.list.setGridSize(QSize(150, 122))
        self.list.setFixedHeight(130)
        self.list.setSpacing(4)
        self.list.itemClicked.connect(self.show)
        queue.addWidget(self.list)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.batch_btn = self._button("primary")
        self.batch_btn.setMinimumHeight(42)
        self.batch_btn.setMinimumWidth(180)
        self.batch_btn.clicked.connect(self.start_batch)
        actions.addWidget(self.batch_btn)
        self.select_suggested_btn = self._button("normal")
        self.select_suggested_btn.setMinimumHeight(40)
        self.select_suggested_btn.clicked.connect(self.select_suggested)
        actions.addWidget(self.select_suggested_btn)
        self.clear_page_btn = self._button("weak")
        self.clear_page_btn.setMinimumHeight(40)
        self.clear_page_btn.clicked.connect(self.clear_page)
        actions.addWidget(self.clear_page_btn)
        actions.addStretch(1)
        self.cancel_batch_btn = self._button("weak")
        self.cancel_batch_btn.clicked.connect(self.cancel_batch)
        self.cancel_batch_btn.hide()
        actions.addWidget(self.cancel_batch_btn)
        queue.addLayout(actions)
        layout.addWidget(self.queue_card)

        self.apply_visual_style()
        self.retranslate()

    def apply_visual_style(self):
        resolved = self.theme_controller.resolved if self.theme_controller is not None else "light"
        self.apply_theme(resolved)

    def apply_theme(self, resolved):
        dark = resolved == "dark"
        bg = "#202020" if dark else "#f5f7fa"
        fg = "#f2f2f2" if dark else "#1f2328"
        muted = "#b6bdc6" if dark else "#697582"
        muted_strong = "#c8d0da" if dark else "#526575"
        region_bg = "#2a2a2a" if dark else "#ffffff"
        border = "#454545" if dark else "#dfe5eb"
        selected_bg = "rgba(96,205,255,32)" if dark else "#e8f2fb"
        selected_fg = "#60cdff" if dark else "#0f6cbd"
        hover_bg = "#30343a" if dark else "#fbfdff"
        hover_border = "#5a9bc7" if dark else "#9fc6e8"
        item_border = "#454b52" if dark else "#e0e5ea"
        handle = "rgba(255,255,255,0.08)" if dark else "rgba(0,0,0,0.04)"
        manual_green = "#63d6a0" if dark else "#18794e"
        manual_bg = "#166b47" if dark else "#1f7a4e"
        for label in (self.subtitle_label, self.legend, self.filter_summary):
            label.setStyleSheet(f"color:{muted};")
        for label in (self.summary, self.input, self.output_label, self.current_state):
            label.setStyleSheet(f"color:{muted_strong};")
        self.title_label.setStyleSheet(
            f"font-size:22px;font-weight:700;color:{fg};"
        )
        self.manual_state.setStyleSheet(f"color:{manual_green};font-weight:700;")
        self.setStyleSheet(
            f"QWidget#TextCleanupTab {{ background:{bg}; color:{fg}; }}"
            f"QSplitter#TextCleanupWork::handle {{ background:{handle}; }}"
            f"QListWidget#TextCleanupRegions {{ background:{region_bg}; border:1px solid {border}; border-radius:8px; padding:4px; outline:none; }}"
            f"QListWidget#TextCleanupRegions::item {{ min-height:34px; padding:4px 6px; color:{fg}; border-radius:6px; }}"
            f"QListWidget#TextCleanupRegions::item:selected {{ background:{selected_bg}; color:{selected_fg}; }}"
            "QListWidget#TextCleanupFilmstrip { background:transparent; border:none; outline:none; }"
            f"QListWidget#TextCleanupFilmstrip::item {{ border:1px solid {item_border}; border-radius:8px; padding:5px; margin:2px; background:{region_bg}; color:{fg}; }}"
            f"QListWidget#TextCleanupFilmstrip::item:hover {{ border:1px solid {hover_border}; background:{hover_bg}; }}"
            f"QListWidget#TextCleanupFilmstrip::item:selected {{ border:2px solid {selected_fg}; background:{selected_bg}; color:{selected_fg}; font-weight:700; }}"
            f"QPushButton#TextCleanupManualDraw:checked {{ background:{manual_bg}; color:white; border:2px solid #38b877; font-weight:700; }}"
            "QPushButton[primaryAction='true'] { background:#0f6cbd; color:white; font-weight:600; }"
            "QPushButton[weakAction='true'] { border:0; background:transparent; }"
        )

    def toggle_filter_controls(self):
        self._filter_controls_expanded = not self._filter_controls_expanded
        self.filter_controls.setVisible(self._filter_controls_expanded)
        self.update_filter_toggle_text()

    def update_filter_toggle_text(self):
        self.filter_toggle_btn.setText(
            self._tr("收起筛选参数") if self._filter_controls_expanded
            else self._tr("调整筛选参数…")
        )

    def update_filter_summary(self, *_):
        self.filter_summary.setText(
            self._tr("最小高 {height} · 最小面积 {area} · 最低置信度 {confidence:.2f}").format(
                height=self.min_height.value(),
                area=self.min_area.value(),
                confidence=self.min_conf.value(),
            )
        )

    def change_manual_draw_mode(self, enabled):
        self.preview.set_draw_mode(bool(enabled))
        self.update_add_button_text()

    def pick_input(self):
        value = QFileDialog.getExistingDirectory(
            self,
            self._tr("选择待去字幕图片目录"),
            str(self.folder or self.app_dir),
        )
        if value:
            new_folder = Path(value)
            changed = self.folder is None or new_folder.resolve() != self.folder.resolve()
            self.folder = new_folder
            self.input.setText(value)
            if changed:
                self.records = []
                self.current = -1
                self.page = 0
                self.refresh()
            self.schedule_save()
            self.bar.setRange(0, 0)
            self.bar.setFormat(self._tr("准备扫描…"))
            QTimer.singleShot(0, self.start_scan)

    def pick_output(self):
        value = QFileDialog.getExistingDirectory(
            self,
            self._tr("选择输出目录（只写新文件）"),
            str(self.output or self.app_dir),
        )
        if value:
            self.output = Path(value)
            self.output_label.setText(value)
            self.schedule_save()

    def state_records(self):
        try:
            return self.backend.text_cleanup_state_records(self.folder) if self.folder else {}
        except Exception:
            return {}

    def start_scan(self):
        if not self.folder or self.thread and self.thread.isRunning():
            return
        self.scan.setEnabled(False)
        self.pick_input_btn.setEnabled(False)
        self.cancel_scan_btn.setEnabled(True);self.cancel_scan_btn.show()
        self.bar.show()
        self.bar.setRange(0, 0)
        self.thread = QThread(self)
        self.worker = TextScan(
            self.backend,
            self.folder,
            self.state_records(),
            cancellation_exception=self.cancellation_exception,
        )
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.scan_progress)
        self.worker.finished.connect(self.scanned)
        self.worker.failed.connect(
            lambda error: QMessageBox.critical(self, self._tr("扫描失败"), error)
        )
        self.worker.cancelled.connect(self.scan_cancelled)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.worker.cancelled.connect(self.thread.quit)
        self.thread.finished.connect(self.done)
        self.thread.start(QThread.Priority.LowPriority)

    def cancel_scan(self):
        if self.thread and self.thread.isRunning():
            self.thread.requestInterruption()
            self.cancel_scan_btn.setEnabled(False)
            self.bar.setFormat(self._tr("正在取消扫描…"))

    def scan_cancelled(self):
        self.bar.setRange(0, 1);self.bar.setValue(0)
        self.bar.setFormat(self._tr("扫描已取消"))

    def scan_progress(self, current, total, name):
        self.bar.setRange(0, total)
        self.bar.setValue(current)
        self.bar.setFormat(self._tr("扫描文字 {current}/{total}: {name}").format(current=current,total=total,name=name))

    def scanned(self, records):
        self.records = records
        self.current = -1
        self.page = 0
        self.refresh()
        self.schedule_save()
        self.bar.setFormat(self._tr("扫描完成：{count} 张").format(count=len(records)))

    def done(self):
        self.scan.setEnabled(True)
        self.pick_input_btn.setEnabled(True)
        self.batch_btn.setEnabled(True)
        self.cancel_scan_btn.hide();self.cancel_scan_btn.setEnabled(True)
        self.cancel_batch_btn.hide();self.cancel_batch_btn.setEnabled(True)
        self.worker = None
        self.thread.deleteLater()
        self.thread = None

    def eligible(self, record):
        return self.backend.text_cleanup_eligible(
            record,
            min_height=self.min_height.value(),
            min_area=self.min_area.value(),
            min_conf=self.min_conf.value(),
        )

    def current_size(self, record):
        if (
            self.current >= 0
            and self.records[self.current] is record
            and self.preview.img is not None
        ):
            record.height, record.width = self.preview.img.shape[:2]
            return record.height, record.width
        return self.backend.text_cleanup_ensure_size(record)

    def filtered(self):
        mode = _combo_value(self.view)
        sort_mode = _combo_value(self.sort)
        output = []
        metrics = {}
        for index, record in enumerate(self.records):
            good = self.eligible(record)
            selected = sum(
                bool(record.selected[item])
                for item in good
                if item < len(record.selected)
            )
            confidence = max(
                (
                    float(record.scores[item])
                    if item < len(record.scores)
                    else 1.0
                )
                for item in good
            ) if good else 0.0
            if mode == "仅显示需要修复" and not selected:
                continue
            if mode == "仅显示有文字" and not good:
                continue
            if mode == "仅显示人工修改" and not any(record.manual):
                continue
            output.append(index)
            metrics[index] = (len(good), selected, confidence)

        if sort_mode == "原始顺序":
            return output

        def sort_key(index):
            detected, selected, confidence = metrics[index]
            record = self.records[index]
            if sort_mode == "有效检测数量：多→少":
                return (-detected, -selected, -confidence, index)
            if sort_mode == "最高置信度：高→低":
                return (-confidence, -detected, -selected, index)
            if sort_mode == "文件名：A→Z":
                return (record.path.name.casefold(), index)
            priority = 0 if selected else (1 if detected else 2)
            return (priority, -selected, -detected, -confidence, index)

        return sorted(output, key=sort_key)

    def status_text(self, record):
        good = self.eligible(record)
        return (
            f"{record.path.name}\n"
            + self._tr("有效检测 {detected} · 已选 {selected}{manual}").format(
                detected=len(good),
                selected=sum(record.selected[index] for index in good),
                manual=self._tr(" · 人工") if any(record.manual) else "",
            )
        )

    def placeholder(self):
        pixmap = QPixmap(110, 110)
        pixmap.fill(QColor("#e8edf2"))
        return pixmap

    def refresh(self, preserve=True):
        old = self.current
        scroll = self.list.horizontalScrollBar().value()
        self.visible = self.filtered()
        pages = max(1, math.ceil(len(self.visible) / self.PAGE_SIZE))
        self.page = min(self.page, pages - 1)
        shown = self.visible[
            self.page * self.PAGE_SIZE : (self.page + 1) * self.PAGE_SIZE
        ]
        self.thumb_token += 1
        token = self.thumb_token
        self.list.clear()
        self.item_by_record = {}
        for index in shown:
            item = QListWidgetItem(
                QIcon(self.placeholder()),
                self.status_text(self.records[index]),
            )
            item.setData(Qt.UserRole, index)
            self.list.addItem(item)
            self.item_by_record[index] = item
        start = self.page * self.PAGE_SIZE + 1 if shown else 0
        end = start + len(shown) - 1 if shown else 0
        self.page_label.setText(
            self._tr("第 {page}/{pages} 页 · 第 {start}–{end} / {total} 张").format(
                page=self.page + 1, pages=pages,
                start=start, end=end, total=len(self.visible),
            )
        )
        self.prev_page.setEnabled(self.page > 0)
        self.next_page.setEnabled(self.page + 1 < pages)
        self.update_summary()
        self.start_thumbnails(token, shown)
        if old in self.item_by_record:
            self.list.setCurrentItem(self.item_by_record[old])
            if preserve:
                QTimer.singleShot(
                    0,
                    lambda: self.list.horizontalScrollBar().setValue(scroll),
                )
        elif old >= 0:
            # The right preview must never keep editing a record that is no
            # longer on the displayed page/filter. It made page navigation
            # misleading and allowed selected-region actions on a hidden image.
            self.current = -1
            self.preview.set_data(None, [], [], [])
            self.current_name.setText(self._tr("未选择图片"))
            self.current_state.setText("")
            self.boxes.blockSignals(True)
            self.boxes.clear()
            self.boxes.blockSignals(False)

    def sync_review_priority(self, follow_current=False):
        """Refresh a changed queue without restarting thumbnails for static order.

        For edits to a single image, follow that image to its new page.
        Page-wide actions instead retain the page selected at click time.
        """
        updated = self.filtered()
        if updated == self.visible:
            return
        if follow_current and self.current in updated:
            self.page = updated.index(self.current) // self.PAGE_SIZE
        self.refresh(False)

    def filter_changed(self, *_):
        self.page = 0
        self.refresh(False)

    def change_page(self, delta):
        self.page = max(0, self.page + delta)
        self.refresh(False)

    def start_thumbnails(self, token, indices):
        missing = []
        for index in indices:
            value = self.thumb_memory.get(_path_key(self.records[index].path))
            if value is not None:
                self.thumb_memory.move_to_end(_path_key(self.records[index].path))
                self.thumbnail_ready(token, index, value)
            else:
                missing.append((index, self.records[index]))
        if not missing:
            return
        thread = QThread(self)
        worker = ThumbnailWorker(token, missing, self.thumbnail_cache)
        thread._subtitle_worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.ready.connect(self.thumbnail_ready)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(lambda current=thread: self.thumb_done(current))
        self.thumb_threads.append(thread)
        thread.start()

    def thumb_done(self, thread):
        if thread in self.thumb_threads:
            self.thumb_threads.remove(thread)
        thread.deleteLater()

    def thumbnail_ready(self, token, index, image):
        cache_key = _path_key(self.records[index].path)
        self.thumb_memory[cache_key] = image
        self.thumb_memory.move_to_end(cache_key)
        while len(self.thumb_memory) > 600:
            self.thumb_memory.popitem(last=False)
        if token == self.thumb_token and index in self.item_by_record:
            self.item_by_record[index].setIcon(QIcon(QPixmap.fromImage(image)))

    def show(self, item):
        self.current = item.data(Qt.UserRole)
        record = self.records[self.current]
        image = self.backend.text_cleanup_load_image(record.path)
        self.preview.set_data(
            image,
            record.boxes,
            record.selected,
            record.manual,
        )
        self.current_name.setText(record.path.name)
        self.refresh_boxes()

    def move_image(self, delta):
        if not self.visible:
            return
        try:
            position = self.visible.index(self.current)
        except ValueError:
            position = -1
        index = self.visible[max(0, min(len(self.visible) - 1, position + delta))]
        if index not in self.item_by_record:
            self.page = self.visible.index(index) // self.PAGE_SIZE
            self.refresh(False)
        self.list.setCurrentItem(self.item_by_record[index])
        self.show(self.item_by_record[index])

    def refresh_boxes(self):
        self.boxes.blockSignals(True)
        self.boxes.clear()
        if self.current >= 0:
            record = self.records[self.current]
            eligible = self.eligible(record)
            selected_count = sum(
                bool(record.selected[index])
                for index in eligible
                if index < len(record.selected)
            )
            self.current_state.setText(
                self._tr("{regions} 个区域 · 已选 {selected}").format(
                    regions=len(record.boxes),
                    selected=selected_count,
                )
            )
            for index, box in enumerate(record.boxes):
                points = np.asarray(box)
                state = (
                    self._tr("建议修复")
                    if index < len(record.suggested) and record.suggested[index]
                    else self._tr("检测到文字")
                )
                state += self._tr("（人工）") if record.manual[index] else ""
                item = QListWidgetItem(
                    self._tr("{state} · 区域 {index}: ").format(
                        state=state,
                        index=index + 1,
                    )
                    + f"{points[:, 0].min()},{points[:, 1].min()} - "
                    f"{points[:, 0].max()},{points[:, 1].max()}"
                )
                item.setData(Qt.UserRole, index)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.Checked if record.selected[index] else Qt.Unchecked
                )
                self.boxes.addItem(item)
        self.boxes.blockSignals(False)

    def update_item(self, index):
        if index in self.item_by_record:
            self.item_by_record[index].setText(
                self.status_text(self.records[index])
            )

    def checked(self, item):
        if self.current < 0:
            return
        record = self.records[self.current]
        index = item.data(Qt.UserRole)
        record.selected[index] = item.checkState() == Qt.Checked
        record.manual[index] = True
        self.preview.set_data(
            self.preview.img,
            record.boxes,
            record.selected,
            record.manual,
        )
        self.update_item(self.current)
        self.update_summary()
        self.sync_review_priority(follow_current=True)
        self.schedule_save()

    def new_box(self, box):
        if self.current < 0:
            return
        record = self.records[self.current]
        record.boxes.append(box)
        record.suggested.append(False)
        record.selected.append(True)
        record.manual.append(True)
        record.scores.append(1.0)
        self.preview.set_data(
            self.preview.img,
            record.boxes,
            record.selected,
            record.manual,
        )
        self.refresh_boxes()
        self.update_item(self.current)
        self.update_summary()
        self.sync_review_priority(follow_current=True)
        self.schedule_save()

    def delete(self):
        if self.current < 0:
            return
        record = self.records[self.current]
        for index in sorted(
            (item.data(Qt.UserRole) for item in self.boxes.selectedItems()),
            reverse=True,
        ):
            for values in (
                record.boxes,
                record.selected,
                record.manual,
                record.scores,
                record.suggested,
            ):
                del values[index]
        self.preview.set_data(
            self.preview.img,
            record.boxes,
            record.selected,
            record.manual,
        )
        self.refresh_boxes()
        self.update_item(self.current)
        self.update_summary()
        self.sync_review_priority(follow_current=True)
        self.schedule_save()

    def select_suggested(self):
        page_indices = list(self.visible[
            self.page * self.PAGE_SIZE : (self.page + 1) * self.PAGE_SIZE
        ])
        for index in page_indices:
            record = self.records[index]
            for box_index, suggested in enumerate(record.suggested):
                if suggested:
                    record.selected[box_index] = True
                    record.manual[box_index] = True
            self.update_item(index)
        if self.current >= 0:
            record = self.records[self.current]
            self.preview.set_data(
                self.preview.img,
                record.boxes,
                record.selected,
                record.manual,
            )
            self.refresh_boxes()
        self.update_summary()
        self.sync_review_priority()
        self.schedule_save()

    def clear_page(self):
        page_indices = list(self.visible[
            self.page * self.PAGE_SIZE : (self.page + 1) * self.PAGE_SIZE
        ])
        for index in page_indices:
            record = self.records[index]
            record.selected = [False] * len(record.selected)
            record.manual = [True] * len(record.manual)
            self.update_item(index)
        if self.current >= 0:
            record = self.records[self.current]
            self.preview.set_data(
                self.preview.img,
                record.boxes,
                record.selected,
                record.manual,
            )
            self.refresh_boxes()
        self.update_summary()
        self.sync_review_priority()
        self.schedule_save()

    def update_summary(self):
        detected = sum(len(self.eligible(record)) for record in self.records)
        selected = sum(
            sum(record.selected[index] for index in self.eligible(record))
            for record in self.records
        )
        manual = sum(any(record.manual) for record in self.records)
        self.summary.setText(
            self._tr("有效检测：{detected} · 已选修复：{selected} · 人工修改：{manual}").format(
                detected=detected, selected=selected, manual=manual
            )
        )

    def preview_repair(self):
        if self.current < 0:
            return
        try:
            if (
                _combo_value(self.method) == "AI 修复（MI-GAN）"
                and not self.backend.text_cleanup_migan_ready()
            ):
                QMessageBox.information(
                    self,
                    self._tr("首次使用 MI-GAN"),
                    self._tr("首次使用会自动从上游下载约 28 MB 的 MI-GAN 模型。下载完成后会自动校验文件。"),
                )
            image = self.backend.text_cleanup_repair(
                self.records[self.current],
                method=_combo_value(self.method),
                expand=self.expand.value(),
                radius=self.radius.value(),
            )
            self.preview.set_data(image, [], [], [])
        except Exception as exc:
            QMessageBox.critical(self, self._tr("预览修复失败"), str(exc))

    def start_batch(self):
        if not self.folder or not self.output or not self.records:
            QMessageBox.information(
                self,
                self._tr("缺少内容"),
                self._tr("请先选择输入、输出目录并扫描文字。"),
            )
            return
        if self.thread and self.thread.isRunning():
            return
        if (
            self.output.resolve() == self.folder.resolve()
            or self.folder.resolve() in self.output.resolve().parents
        ):
            QMessageBox.warning(
                self,
                self._tr("输出目录无效"),
                self._tr("输出目录必须是源目录以外的新目录。"),
            )
            return
        self.scan.setEnabled(False)
        self.pick_input_btn.setEnabled(False)
        self.batch_btn.setEnabled(False)
        self.cancel_batch_btn.setEnabled(True);self.cancel_batch_btn.show()
        self.bar.show()
        self.bar.setRange(0, len(self.records))
        self.bar.setValue(0)
        self.bar.setFormat(self._tr("批量处理准备中…"))
        self.thread = QThread(self)
        self.worker = TextCleanupBatchWorker(
            self.backend,
            self.folder,
            self.output,
            self.records,
            _combo_value(self.method),
            self.expand.value(),
            self.radius.value(),
            cancellation_exception=self.cancellation_exception,
        )
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.batch_progress)
        self.worker.finished.connect(self.batch_done)
        self.worker.failed.connect(self.batch_failed)
        self.worker.cancelled.connect(self.batch_cancelled)
        self.worker.finished.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.worker.cancelled.connect(self.thread.quit)
        self.thread.finished.connect(self.done)
        self.thread.start(QThread.Priority.LowPriority)

    def cancel_batch(self):
        if self.thread and self.thread.isRunning():
            self.thread.requestInterruption()
            self.cancel_batch_btn.setEnabled(False)
            self.bar.setFormat(self._tr("正在取消批量处理…"))

    def batch_cancelled(self):
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.bar.setFormat(self._tr("批量处理已取消"))

    def batch_progress(self, current, total, name):
        self.bar.setRange(0, total)
        self.bar.setValue(current)
        self.bar.setFormat(self._tr("批量处理 {current}/{total}: {name}").format(current=current,total=total,name=name))

    def batch_done(self, result):
        self.bar.setFormat(self._tr("批量处理完成：{count} 张").format(count=result.written))
        QMessageBox.information(
            self,
            self._tr("批量处理完成"),
            self._tr("已写入 {count} 张图片到新目录：\n{output}\n\n源图片未被修改。").format(count=result.written,output=self.output),
        )

    def batch_failed(self, error):
        self.bar.setFormat(self._tr("批量处理失败"))
        QMessageBox.critical(self, self._tr("批量处理失败"), error)

    def restore(self):
        try:
            state = self.backend.text_cleanup_load_state()
            self.folder = state.folder
            self.output = state.output
            self.input.setText(
                str(self.folder) if self.folder else self._tr("未选择输入目录")
            )
            self.output_label.setText(
                str(self.output) if self.output else self._tr("未选择输出目录")
            )
            _set_combo_value(self.method, state.method)
            self.expand.setValue(state.expand)
            self.radius.setValue(state.radius)
            self.min_height.setValue(state.min_height)
            self.min_area.setValue(state.min_area)
            self.min_conf.setValue(state.min_conf)
            self.records = list(state.records)
            if self.records:
                self.refresh(False)
        except Exception:
            pass

    def schedule_save(self):
        self.save_timer.start(450)

    def save(self):
        try:
            self.backend.text_cleanup_save_state(
                folder=self.folder,
                output=self.output,
                records=self.records,
                method=_combo_value(self.method),
                expand=self.expand.value(),
                radius=self.radius.value(),
                min_height=self.min_height.value(),
                min_area=self.min_area.value(),
                min_conf=self.min_conf.value(),
            )
        except Exception:
            pass
