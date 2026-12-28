"""自动裁剪 Qt review presentation.

The feature/backend contract remains outside this module.  QFluentWidgets is an
optional presentation dependency: normal installers/Portable include it, while
source environments without it retain a legacy Qt fallback instead of failing
application startup.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import (
    QCoreApplication,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QThread,
    QTimer,
    Qt,
    Signal,
    QSize,
    QRectF,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QSizeGrip,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
import pyqtgraph as pg

from .thumbnail import ThumbnailWorker


def _load_fluent():
    try:
        from qfluentwidgets import (
            BodyLabel,
            CaptionLabel,
            FluentIcon,
            PrimaryPushButton,
            PushButton,
            SimpleCardWidget,
            StrongBodyLabel,
            Theme,
            TransparentPushButton,
            TransparentToolButton,
            isDarkTheme,
            setTheme,
        )
    except ImportError:
        return None
    return {
        "BodyLabel": BodyLabel,
        "CaptionLabel": CaptionLabel,
        "FluentIcon": FluentIcon,
        "PrimaryPushButton": PrimaryPushButton,
        "PushButton": PushButton,
        "SimpleCardWidget": SimpleCardWidget,
        "StrongBodyLabel": StrongBodyLabel,
        "Theme": Theme,
        "TransparentPushButton": TransparentPushButton,
        "TransparentToolButton": TransparentToolButton,
        "isDarkTheme": isDarkTheme,
        "setTheme": setTheme,
    }


class AutoCropFilmstripList(QListWidget):
    """Native icon view with a one-row default size hint and normal expansion."""

    DEFAULT_HEIGHT = 146

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setHeight(self.DEFAULT_HEIGHT)
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setHeight(self.DEFAULT_HEIGHT)
        return hint


class AspectPixmapLabel(QLabel):
    """Keep a source pixmap fitted to the current label without cropping."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source_pixmap = QPixmap()
        self.setAlignment(Qt.AlignCenter)

    def set_source_pixmap(self, pixmap):
        self._source_pixmap = QPixmap(pixmap) if pixmap is not None else QPixmap()
        self._rescale()

    def clear(self):
        self._source_pixmap = QPixmap()
        super().clear()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self):
        if self._source_pixmap.isNull():
            super().clear()
            return
        size = self.contentsRect().size()
        if size.width() <= 0 or size.height() <= 0:
            return
        super().setPixmap(
            self._source_pixmap.scaled(
                size,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )


class AutoCropROIWidget(QWidget):
    regionChanged = Signal(object)
    regionChangeFinished = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image = None
        self.image_size = (0, 0)
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = pg.GraphicsLayoutWidget()
        layout.addWidget(self.canvas)
        # Image pixels must remain square at every splitter/window size.
        # Earlier we disabled aspect lock to work around clipping, which made
        # portrait sources visibly stretch when the review pane was resized.
        # ROI maxBounds constrains editing; the ViewBox itself stays free to
        # expand either axis so the complete source remains visible.
        self.view = self.canvas.addViewBox(lockAspect=True, enableMenu=False)
        self.view.setAspectLocked(True, ratio=1)
        self.view.setMouseEnabled(x=False, y=False)
        self.view.invertY(True)
        self.image_item = pg.ImageItem()
        self.image_item.setOpts(axisOrder="row-major")
        self.view.addItem(self.image_item)

        # Create the editable ROI and all native-backed pyqtgraph handles once
        # for the lifetime of this widget. Repeatedly destroying/recreating
        # RectROI Handle wrappers eventually corrupted Python/Shiboken GC on
        # Windows during rapid review navigation.
        self.roi = pg.RectROI(
            [0, 0],
            [1, 1],
            sideScalers=False,
            maxBounds=QRectF(0, 0, 1, 1),
            movable=True,
            rotatable=False,
            resizable=True,
            removable=False,
            invertible=False,
            scaleSnap=True,
            translateSnap=True,
            snapSize=1,
            pen=pg.mkPen("#32e675", width=2),
        )
        for handle in list(self.roi.getHandles()):
            self.roi.removeHandle(handle)
        for pos, center in (
            ([0, 0], [1, 1]),
            ([0.5, 0], [0.5, 1]),
            ([1, 0], [0, 1]),
            ([0, 0.5], [1, 0.5]),
            ([1, 0.5], [0, 0.5]),
            ([0, 1], [1, 0]),
            ([0.5, 1], [0.5, 0]),
            ([1, 1], [0, 0]),
        ):
            self.roi.addScaleHandle(pos, center)
        self.view.addItem(self.roi)
        self.roi.sigRegionChanged.connect(self._changed)
        self.roi.sigRegionChangeFinished.connect(self._finished)
        self.roi.setVisible(False)

        self.auto_outline = pg.PlotCurveItem(
            [],
            [],
            pen=pg.mkPen("#4aa3ff", width=2, style=Qt.DashLine),
        )
        self.view.addItem(self.auto_outline)
        self.auto_outline.setVisible(False)
        self.set_theme(False)

    @staticmethod
    def normalized_box(box, image_size):
        w, h = map(int, image_size)
        x0, y0, x1, y1 = map(lambda v: int(round(float(v))), box)
        x0 = max(0, min(max(0, w - 1), x0))
        y0 = max(0, min(max(0, h - 1), y0))
        x1 = max(x0 + 1, min(w, x1))
        y1 = max(y0 + 1, min(h, y1))
        return [x0, y0, x1, y1]

    def set_theme(self, dark):
        self.canvas.setBackground("#171717" if dark else "#f4f5f7")

    def set_data(self, bgr, box, auto_box):
        self._loading = True
        try:
            self.image = bgr
            if bgr is None or not bgr.size:
                self.image_item.clear()
                self.image_size = (0, 0)
                self.roi.setVisible(False)
                self.auto_outline.setVisible(False)
                return

            h, w = bgr.shape[:2]
            self.image_size = (w, h)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            self.image_item.setImage(rgb, autoLevels=False, levels=(0, 255))

            pad_x = max(16.0, w * 0.04)
            pad_y = max(16.0, h * 0.04)
            self._fit_padding = (pad_x, pad_y)
            self._fit_source()

            auto = self.normalized_box(auto_box, (w, h))
            ax0, ay0, ax1, ay1 = auto
            self.auto_outline.setData(
                [ax0, ax1, ax1, ax0, ax0],
                [ay0, ay0, ay1, ay1, ay0],
            )
            self.auto_outline.setVisible(True)

            current = self.normalized_box(box, (w, h))
            x0, y0, x1, y1 = current
            self.roi.maxBounds = QRectF(0, 0, w, h)
            self.roi.setPos([x0, y0], finish=False)
            self.roi.setSize([x1 - x0, y1 - y0], finish=False)
            self.roi.setVisible(True)
        finally:
            self._loading = False

        # The dialog may not have its final splitter geometry yet. Re-fit once
        # Qt completes the layout, and again on later resize events.
        QTimer.singleShot(0, self._fit_source)

    def _fit_source(self):
        w, h = self.image_size
        if w <= 0 or h <= 0:
            return
        pad_x, pad_y = getattr(
            self,
            "_fit_padding",
            (max(16.0, w * 0.04), max(16.0, h * 0.04)),
        )
        # Request one padded source rectangle. With aspectLocked=1 and no
        # restrictive ViewBox limits, pyqtgraph expands the orthogonal axis as
        # needed to contain this entire rect while preserving square pixels.
        self.view.setRange(
            rect=QRectF(
                -pad_x,
                -pad_y,
                w + pad_x * 2,
                h + pad_y * 2,
            ),
            padding=0,
            disableAutoRange=True,
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.image_size != (0, 0):
            QTimer.singleShot(0, self._fit_source)

    def box(self):
        if self.roi is None:
            return None
        state = self.roi.getState()
        pos = state["pos"]
        size = state["size"]
        return self.normalized_box(
            [pos.x(), pos.y(), pos.x() + size.x(), pos.y() + size.y()],
            self.image_size,
        )

    def set_box(self, box):
        if self.roi is None:
            return
        x0, y0, x1, y1 = self.normalized_box(box, self.image_size)
        self._loading = True
        self.roi.setPos([x0, y0], finish=False)
        self.roi.setSize([x1 - x0, y1 - y0], finish=False)
        self._loading = False
        self.regionChanged.emit([x0, y0, x1, y1])

    def _changed(self, *_):
        if self._loading:
            return
        box = self.box()
        if box:
            self.regionChanged.emit(box)

    def _finished(self, *_):
        if self._loading:
            return
        box = self.box()
        if box:
            self.regionChangeFinished.emit(box)


class AutoCropReviewDialog(QDialog):
    """Production 自动裁剪 review dialog.

    QFluentWidgets presentation is preferred when installed.  Backend methods
    are injected explicitly and remain the source of truth for all decisions.
    """

    _preferred_theme = "light"

    def __init__(
        self,
        backend,
        records,
        changed,
        thumbnail_cache,
        parent=None,
        event_logger=None,
        theme_controller=None,
    ):
        super().__init__(parent)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self._window_drag_offset = None
        self.backend = backend
        self._event_logger = event_logger or (lambda _name, **_fields: None)
        self.records = backend.auto_crop_review_records(records)
        self.changed = changed
        self.thumbnail_cache = Path(thumbnail_cache)
        self.current = -1
        self.current_image = None
        self.current_sample_id = None

        self.thumb_generation = 0
        self.thumb_threads = []
        self.thumb_icons = {}
        self._thumb_token_ids = {}
        self._cleaned = False
        self._decision_in_flight = False

        self._fluent = _load_fluent()
        self._theme_controller = theme_controller
        self._initial_global_dark = (
            bool(self._fluent["isDarkTheme"]()) if self._fluent else False
        )
        self._preferred_theme = (
            theme_controller.resolved
            if theme_controller is not None
            else type(self)._preferred_theme
        )
        if theme_controller is not None:
            theme_controller.resolved_changed.connect(self.apply_theme)
        if self._fluent:
            self._fluent["setTheme"](
                self._fluent["Theme"].DARK
                if self._preferred_theme == "dark"
                else self._fluent["Theme"].LIGHT
            )

        self.setObjectName("AutoCropReviewDialog")
        self.resize(1450, 860)

        if self._fluent:
            self._ui_fluent()
        else:
            self._ui_fallback()

        self.retranslate()
        self.apply_theme(self._preferred_theme)
        self.reload()

        # Navigation belongs to this review window, including when focus is on
        # the preview or a decision button. Do not depend on thumbnail timing
        # or on QListView's spatial navigation at a wrapped row boundary.
        for key, step in (("Left", -1), ("Right", 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(lambda step=step: self._move_candidate(step))

    def showEvent(self, event):
        super().showEvent(event)
        if self.items.count():
            self.items.setFocus(Qt.OtherFocusReason)

    def _move_candidate(self, step):
        # Never change the sample underneath an unfinished crop or save.
        if (
            self._decision_in_flight
            or not self.items.isEnabled()
            or QGuiApplication.mouseButtons() & Qt.LeftButton
        ):
            return
        row = self.items.currentRow() + step
        if 0 <= row < self.items.count():
            # Use the same single preview update path as thumbnail clicks.
            self.items.setCurrentRow(row)
            self.items.scrollToItem(self.items.item(row))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 58:
            self._window_drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self._window_drag_offset is not None
            and event.buttons() & Qt.LeftButton
        ):
            self.move(
                event.globalPosition().toPoint() - self._window_drag_offset
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._window_drag_offset = None
        super().mouseReleaseEvent(event)

    @staticmethod
    def pixmap_from_bgr(img, max_w=520, max_h=440):
        if img is None or not img.size:
            return QPixmap()
        h, w = img.shape[:2]
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        qimage = QImage(
            rgb.data,
            w,
            h,
            rgb.strides[0],
            QImage.Format_RGB888,
        ).copy()
        return QPixmap.fromImage(qimage).scaled(
            max_w,
            max_h,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )

    def _ui_fluent(self):
        api = self._fluent
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.header_title = api["StrongBodyLabel"]("")
        header.addWidget(self.header_title)
        header.addStretch(1)
        self.count_label = api["CaptionLabel"]("0 / 0")
        header.addWidget(self.count_label)
        self.theme_button = api["TransparentToolButton"](
            api["FluentIcon"].QUIET_HOURS
        )
        self.theme_button.setFixedSize(36, 32)
        self.theme_button.setIconSize(QSize(16, 16))
        self.theme_button.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme_button)
        root.addLayout(header)

        self.work_splitter = QSplitter(Qt.Horizontal)
        self.work_splitter.setObjectName("AutoCropWorkSplitter")
        self.work_splitter.setChildrenCollapsible(False)
        self.work_splitter.setHandleWidth(8)
        self.work_splitter.setOpaqueResize(True)
        work = self.work_splitter
        self.roi_card = api["SimpleCardWidget"]()
        roi_layout = QVBoxLayout(self.roi_card)
        roi_layout.setContentsMargins(10, 10, 10, 10)
        roi_layout.setSpacing(7)
        self.roi_hint = api["CaptionLabel"]("")
        roi_layout.addWidget(self.roi_hint)
        self.roi_preview = AutoCropROIWidget()
        self.roi_preview.regionChanged.connect(self.roi_changed)
        self.roi_preview.regionChangeFinished.connect(self.roi_finished)
        roi_layout.addWidget(self.roi_preview, 1)
        work.addWidget(self.roi_card)

        self.inspector_card = api["SimpleCardWidget"]()
        inspector_layout = QVBoxLayout(self.inspector_card)
        inspector_layout.setContentsMargins(10, 10, 10, 10)
        inspector_layout.setSpacing(8)
        self.crop_title = api["StrongBodyLabel"]("")
        inspector_layout.addWidget(self.crop_title)
        self.info = api["BodyLabel"]("")
        self.info.setWordWrap(True)
        inspector_layout.addWidget(self.info)
        self.crop_preview = AspectPixmapLabel()
        self.crop_preview.setObjectName("AutoCropCropPreview")
        self.crop_preview.setMinimumSize(220, 220)
        self.crop_preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.crop_opacity = QGraphicsOpacityEffect(self.crop_preview)
        self.crop_preview.setGraphicsEffect(self.crop_opacity)
        self.crop_fade = QPropertyAnimation(self.crop_opacity, b"opacity", self)
        self.crop_fade.setDuration(140)
        self.crop_fade.setEasingCurve(QEasingCurve.OutCubic)
        inspector_layout.addWidget(self.crop_preview, 1)
        work.addWidget(self.inspector_card)
        self.roi_card.setMinimumWidth(420)
        self.inspector_card.setMinimumWidth(260)
        work.setStretchFactor(0, 3)
        work.setStretchFactor(1, 2)
        work.setSizes([900, 500])

        self.filmstrip_card = api["SimpleCardWidget"]()
        film_layout = QVBoxLayout(self.filmstrip_card)
        film_layout.setContentsMargins(8, 6, 8, 8)
        film_layout.setSpacing(4)
        film_head = QHBoxLayout()
        self.candidates_title = api["StrongBodyLabel"]("")
        film_head.addWidget(self.candidates_title)
        film_head.addStretch(1)
        self.film_count = api["CaptionLabel"]("")
        film_head.addWidget(self.film_count)
        film_layout.addLayout(film_head)

        # QFluentWidgets ListWidget is row-oriented and its delegate compresses
        # IconMode thumbnails.  Use Qt's mature native icon view inside the
        # Fluent card so the Filmstrip shows real, useful thumbnails.
        self.items = AutoCropFilmstripList()
        self.items.setObjectName("AutoCropFilmstrip")
        self.items.setViewMode(QListView.ViewMode.IconMode)
        self.items.setFlow(QListView.Flow.LeftToRight)
        self.items.setWrapping(True)
        self.items.setMovement(QListView.Movement.Static)
        self.items.setResizeMode(QListView.ResizeMode.Adjust)
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.items.setFocusPolicy(Qt.StrongFocus)
        self.items.setIconSize(QSize(116, 116))
        self.items.setGridSize(QSize(136, 146))
        self.items.setSpacing(2)
        self.items.setUniformItemSizes(True)
        # Default to one fully visible candidate row. The surrounding vertical
        # splitter still lets users drag this area upward to reveal more rows.
        self.items.setMinimumHeight(AutoCropFilmstripList.DEFAULT_HEIGHT)
        self.items.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.items.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.items.currentItemChanged.connect(
            lambda current, _previous: self.show_item(current)
        )
        film_layout.addWidget(self.items)

        self.main_splitter = QSplitter(Qt.Vertical)
        self.main_splitter.setObjectName("AutoCropMainSplitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(8)
        self.main_splitter.setOpaqueResize(True)
        self.main_splitter.addWidget(work)
        self.main_splitter.addWidget(self.filmstrip_card)
        # Give spare dialog height to the work area, not the Filmstrip. This
        # keeps the initial candidate viewport to one row while preserving
        # manual expansion through the splitter.
        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setStretchFactor(1, 0)
        root.addWidget(self.main_splitter, 1)
        # Apply the compact one-row split after the top-level layout has its
        # real size. Setting it before show() is overwritten by Qt size hints.
        QTimer.singleShot(0, self._apply_initial_filmstrip_size)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.accept_button = api["PrimaryPushButton"]("")
        self.accept_button.clicked.connect(lambda: self.set_decision("accepted"))
        self.reset_button = api["PushButton"]("")
        self.reset_button.clicked.connect(self.reset_auto_box)
        self.keep_button = api["PushButton"]("")
        self.keep_button.clicked.connect(lambda: self.set_decision("keep_original"))
        self.pending_button = api["TransparentPushButton"]("")
        self.pending_button.clicked.connect(lambda: self.set_decision("pending"))
        for button in (
            self.accept_button,
            self.reset_button,
            self.keep_button,
            self.pending_button,
        ):
            actions.addWidget(button)
        actions.addStretch(1)
        self.close_button = api["TransparentPushButton"]("")
        self.close_button.clicked.connect(self.accept)
        actions.addWidget(self.close_button)
        self.size_grip = QSizeGrip(self)
        actions.addWidget(self.size_grip)
        root.addLayout(actions)

    def _apply_initial_filmstrip_size(self):
        if not hasattr(self, "main_splitter"):
            return
        sizes = self.main_splitter.sizes()
        total = sum(sizes)
        if total <= 0:
            return
        target = 176
        self.main_splitter.setSizes([max(1, total - target), target])

    def _ui_fallback(self):
        root = QVBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        self.items = QListWidget()
        self.items.setMinimumWidth(330)
        self.items.currentItemChanged.connect(
            lambda current, _previous: self.show_item(current)
        )
        split.addWidget(self.items)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        self.header_title = None
        self.candidates_title = None
        self.count_label = QLabel("0 / 0")
        self.film_count = QLabel("")
        self.theme_button = None
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("font-weight:600;")
        right_layout.addWidget(self.info)

        previews = QSplitter(Qt.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.roi_hint = QLabel("")
        left_layout.addWidget(self.roi_hint)
        self.roi_preview = AutoCropROIWidget()
        self.roi_preview.regionChanged.connect(self.roi_changed)
        self.roi_preview.regionChangeFinished.connect(self.roi_finished)
        left_layout.addWidget(self.roi_preview, 1)
        previews.addWidget(left)

        right_crop = QWidget()
        crop_layout = QVBoxLayout(right_crop)
        self.crop_title = QLabel("")
        crop_layout.addWidget(self.crop_title)
        self.crop_preview = AspectPixmapLabel()
        self.crop_preview.setObjectName("AutoCropCropPreview")
        self.crop_preview.setAlignment(Qt.AlignCenter)
        self.crop_preview.setMinimumSize(430, 430)
        crop_layout.addWidget(self.crop_preview, 1)
        previews.addWidget(right_crop)
        previews.setSizes([680, 520])
        right_layout.addWidget(previews, 1)

        actions = QHBoxLayout()
        self.accept_button = QPushButton("")
        self.accept_button.clicked.connect(lambda: self.set_decision("accepted"))
        self.reset_button = QPushButton("")
        self.reset_button.clicked.connect(self.reset_auto_box)
        self.keep_button = QPushButton("")
        self.keep_button.clicked.connect(lambda: self.set_decision("keep_original"))
        self.pending_button = QPushButton("")
        self.pending_button.clicked.connect(lambda: self.set_decision("pending"))
        for button in (
            self.accept_button,
            self.reset_button,
            self.keep_button,
            self.pending_button,
        ):
            actions.addWidget(button)
        actions.addStretch(1)
        self.close_button = QPushButton("")
        self.close_button.clicked.connect(self.accept)
        actions.addWidget(self.close_button)
        self.size_grip = QSizeGrip(self)
        actions.addWidget(self.size_grip)
        right_layout.addLayout(actions)

        split.addWidget(right)
        split.setSizes([340, 1110])
        root.addWidget(split)

    @staticmethod
    def _tr(source):
        return QCoreApplication.translate("AutoCropReviewDialog", source)

    def retranslate(self):
        self.setWindowTitle(self._tr("自动裁剪复核"))
        if self.header_title is not None:
            self.header_title.setText(self._tr("自动裁剪复核"))
        if self.roi_hint is not None:
            self.roi_hint.setText(
                self._tr(
                    "蓝虚线＝自动建议 ｜ 绿框＝当前裁剪框（可拖动 / 四边四角缩放）"
                )
            )
        if self.crop_title is not None:
            self.crop_title.setText(
                self._tr(
                    "当前裁剪结果"
                    if self._fluent
                    else "当前裁剪结果预览"
                )
            )
        if self.candidates_title is not None:
            self.candidates_title.setText(self._tr("候选"))
        self.accept_button.setText(self._tr("接受当前裁剪框"))
        self.reset_button.setText(self._tr("重置为自动建议"))
        self.keep_button.setText(self._tr("保留原图"))
        self.pending_button.setText(self._tr("恢复待定"))
        self.close_button.setText(self._tr("关闭"))

        self._refresh_translated_dynamic_text()
        self._update_theme_tooltip()

    def _refresh_translated_dynamic_text(self):
        self._apply_filmstrip_state_colors()

        total = len(self.records)
        if self.film_count is not None:
            self.film_count.setText(
                self._tr("{count} 张").format(count=total)
            )

        for row in range(self.items.count()):
            item = self.items.item(row)
            sample_id = item.data(Qt.UserRole)
            _index, record = self._record_by_id(sample_id)
            if record is None:
                continue
            if self._fluent:
                item.setText(self.filmstrip_text(record))
            else:
                item.setText(self.label(record))
            item.setToolTip(self.label(record))

        if not self.records:
            self.info.setText(self._tr("当前没有自动裁剪候选"))
            return

        if self.current >= 0 and self.current < len(self.records):
            record = self.records[self.current]
            proposal = self.backend.auto_crop_proposal(record)
            if proposal is not None and self.current_image is not None:
                box = self.roi_preview.box() or proposal.box
                self.update_info(proposal, box)
            elif proposal is None:
                self.info.setText(self._tr("选择自动裁剪候选"))
        elif self.current < 0:
            self.info.setText(self._tr("选择自动裁剪候选"))

    def _update_theme_tooltip(self):
        if self.theme_button is None:
            return
        dark = self._preferred_theme == "dark"
        self.theme_button.setToolTip(
            self._tr("切换到浅色模式")
            if dark
            else self._tr("切换到深色模式")
        )

    def changeEvent(self, event):
        if event.type() == QEvent.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def placeholder_icon(self):
        pix = QPixmap(112, 112)
        pix.fill(QColor("#262626" if self._preferred_theme == "dark" else "#eceff3"))
        return QIcon(pix)

    def proposal_state(self, record):
        proposal = self.backend.auto_crop_proposal(record)
        if proposal is None:
            return self._tr("无建议"), ""
        state = {
            "accepted": self._tr("已接受"),
            "keep_original": self._tr("保留原图"),
            "pending": self._tr("待定"),
        }.get(proposal.decision, proposal.decision)
        edited = self._tr(" · 手调") if proposal.manually_adjusted else ""
        return state, edited

    def filmstrip_text(self, record):
        state, edited = self.proposal_state(record)
        name = record.path.name
        if len(name) > 20:
            name = name[:17] + "…"
        return f"{state}{edited}\n{name}"

    def _apply_filmstrip_state_colors(self):
        dark = self._preferred_theme == "dark"
        palette = (
            {
                "accepted": QColor("#18452d"),
                "keep_original": QColor("#24364f"),
                "pending": QColor("#4a3512"),
            }
            if dark
            else {
                "accepted": QColor("#d8f3df"),
                "keep_original": QColor("#dce9f8"),
                "pending": QColor("#fff0c2"),
            }
        )
        for row in range(self.items.count()):
            item = self.items.item(row)
            sample_id = item.data(Qt.UserRole)
            _index, record = self._record_by_id(sample_id)
            proposal = self.backend.auto_crop_proposal(record) if record else None
            state = getattr(proposal, "decision", "pending") if proposal else "pending"
            item.setData(Qt.BackgroundRole, palette.get(state, palette["pending"]))

    def label(self, record):
        proposal = self.backend.auto_crop_proposal(record)
        if proposal is None:
            return record.path.name
        mark = {
            "accepted": "✓",
            "keep_original": "○",
            "pending": "•",
        }.get(proposal.decision, "•")
        state, edited = self.proposal_state(record)
        return (
            f"{mark} {record.path.name}\n"
            + self._tr("{state}{edited} · 去除 {ratio}").format(
                state=state,
                edited=edited,
                ratio=f"{proposal.removed_area_ratio:.1%}",
            )
        )

    def _record_by_id(self, sample_id):
        for index, record in enumerate(self.records):
            if record.sample_id == sample_id:
                return index, record
        return None, None

    def reload(self, select_id=None):
        if select_id is None:
            select_id = self.current_sample_id
        self.records = self.backend.auto_crop_review_records(self.records)
        self.thumb_generation += 1
        self.items.blockSignals(True)
        try:
            self.items.clear()
            placeholder = self.placeholder_icon()
            for record in self.records:
                icon = self.thumb_icons.get(record.sample_id, placeholder)
                if self._fluent:
                    item = QListWidgetItem(icon, self.filmstrip_text(record))
                else:
                    item = QListWidgetItem(self.label(record))
                item.setData(Qt.UserRole, record.sample_id)
                item.setToolTip(self.label(record))
                self.items.addItem(item)
        finally:
            self.items.blockSignals(False)

        self._apply_filmstrip_state_colors()
        total = len(self.records)
        if self.film_count is not None:
            self.film_count.setText(
                self._tr("{count} 张").format(count=total)
            )

        if not self.records:
            self.current = -1
            self.current_sample_id = None
            self.current_image = None
            self.count_label.setText("0 / 0")
            self.info.setText(self._tr("当前没有自动裁剪候选"))
            self.roi_preview.set_data(None, [0, 0, 1, 1], [0, 0, 1, 1])
            self.crop_preview.clear()
            return

        target_row = 0
        if select_id is not None:
            for row, record in enumerate(self.records):
                if record.sample_id == select_id:
                    target_row = row
                    break

        self.items.blockSignals(True)
        self.items.setCurrentRow(target_row)
        self.items.blockSignals(False)
        self.show_item(self.items.item(target_row))
        self.start_thumbnails()

    def start_thumbnails(self):
        missing = [
            (index, record)
            for index, record in enumerate(self.records)
            if record.sample_id not in self.thumb_icons
        ]
        if not missing:
            return

        self.thumb_generation += 1
        token = self.thumb_generation
        self._thumb_token_ids[token] = {
            index: record.sample_id for index, record in missing
        }

        thread = QThread()
        worker = ThumbnailWorker(token, missing, self.thumbnail_cache)
        thread._thumbnail_worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.ready.connect(self.thumbnail_ready)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(lambda t=thread: self.thumbnail_thread_done(t))
        self.thumb_threads.append(thread)
        thread.start()

    def thumbnail_thread_done(self, thread):
        if thread in self.thumb_threads:
            self.thumb_threads.remove(thread)
        thread.deleteLater()

    def thumbnail_ready(self, token, index, image):
        if token != self.thumb_generation:
            return
        sample_id = self._thumb_token_ids.get(token, {}).get(index)
        if sample_id is None:
            return

        icon = QIcon(QPixmap.fromImage(image))
        self.thumb_icons[sample_id] = icon

        for row in range(self.items.count()):
            item = self.items.item(row)
            if item.data(Qt.UserRole) == sample_id:
                item.setIcon(icon)
                break

    def show_item(self, item):
        if item is None:
            return
        sample_id = item.data(Qt.UserRole)
        index, record = self._record_by_id(sample_id)
        if record is None:
            return
        proposal = self.backend.auto_crop_proposal(record)
        if proposal is None:
            return

        self.current = index
        self.current_sample_id = sample_id
        self.items.setCurrentItem(item)
        self.count_label.setText(f"{index + 1} / {len(self.records)}")

        try:
            with Image.open(record.path) as source:
                try:
                    source.seek(0)
                except EOFError:
                    pass
                source = ImageOps.exif_transpose(source).convert("RGB")
                rgb = np.asarray(source)
            self.current_image = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception:
            return

        self.roi_preview.set_data(
            self.current_image,
            proposal.box,
            proposal.auto_box,
        )
        self.update_crop_preview(proposal.box)
        self.update_info(proposal, proposal.box)

    def update_item(self, record):
        for row in range(self.items.count()):
            item = self.items.item(row)
            if item.data(Qt.UserRole) != record.sample_id:
                continue
            if self._fluent:
                item.setText(self.filmstrip_text(record))
            else:
                item.setText(self.label(record))
            item.setToolTip(self.label(record))
            self._apply_filmstrip_state_colors()
            return

    def update_crop_preview(self, box):
        if self.current_image is None:
            return
        h, w = self.current_image.shape[:2]
        x0, y0, x1, y1 = AutoCropROIWidget.normalized_box(box, (w, h))
        crop = self.current_image[y0:y1, x0:x1]
        self.crop_preview.set_source_pixmap(self.pixmap_from_bgr(crop, 900, 900))
        if hasattr(self, "crop_fade"):
            self.crop_fade.stop()
            self.crop_opacity.setOpacity(0.72)
            self.crop_fade.setStartValue(0.72)
            self.crop_fade.setEndValue(1.0)
            self.crop_fade.start()

    def warning_text(self, code):
        source = {
            "subject_mask_touches_source_edge": "主体遮罩触及原图边缘",
        }.get(code, code)
        return self._tr(source)

    def update_info(self, proposal, box):
        if self.current_image is None or self.current < 0:
            return
        h, w = self.current_image.shape[:2]
        x0, y0, x1, y1 = AutoCropROIWidget.normalized_box(box, (w, h))
        kept = max(0, x1 - x0) * max(0, y1 - y0)
        removed = max(0.0, min(1.0, 1.0 - kept / max(1, w * h)))
        state = {
            "accepted": self._tr("已接受"),
            "keep_original": self._tr("保留原图"),
            "pending": self._tr("待定"),
        }.get(proposal.decision, proposal.decision)
        kind = (
            self._tr("手动调整")
            if list(box) != list(proposal.auto_box)
            else self._tr("自动建议")
        )
        warning = (
            "；".join(self.warning_text(code) for code in proposal.warnings)
            if proposal.warnings
            else self._tr("无")
        )
        self.info.setText(
            f"{self.records[self.current].path.name}\n"
            + self._tr(
                "原图 {width} × {height} → 当前 {crop_width} × {crop_height} · 去除 {removed}"
            ).format(
                width=w,
                height=h,
                crop_width=x1 - x0,
                crop_height=y1 - y0,
                removed=f"{removed:.1%}",
            )
            + "\n"
            + self._tr("状态：{state} · 当前框：{kind}").format(
                state=state,
                kind=kind,
            )
            + "\n"
            + self._tr("alpha≥{alpha} · padding {padding}px").format(
                alpha=f"{proposal.alpha_min:.2f}",
                padding=proposal.padding_px,
            )
            + "\n"
            + self._tr("提示：{warning}").format(warning=warning)
        )

    def roi_changed(self, box):
        if self.current < 0:
            return
        proposal = self.backend.auto_crop_proposal(self.records[self.current])
        if proposal is None:
            return
        self.update_crop_preview(box)
        self.update_info(proposal, box)

    def roi_finished(self, box):
        if self.current < 0 or self.current_image is None:
            return
        record = self.records[self.current]
        h, w = self.current_image.shape[:2]
        try:
            proposal = self.backend.update_auto_crop_box(record, box, (w, h))
            self.changed()
            self.update_item(record)
            self.update_crop_preview(proposal.box)
            self.update_info(proposal, proposal.box)
        except Exception as exc:
            proposal = self.backend.auto_crop_proposal(record)
            if proposal is not None:
                self.roi_preview.set_box(proposal.box)
            QMessageBox.warning(self, self._tr("裁剪框无效"), str(exc))

    def reset_auto_box(self):
        if self.current < 0:
            return
        record = self.records[self.current]
        try:
            proposal = self.backend.reset_auto_crop_box(record)
            self.roi_preview.set_box(proposal.box)
            self.changed()
            self.update_item(record)
            self.update_crop_preview(proposal.box)
            self.update_info(proposal, proposal.box)
        except Exception as exc:
            QMessageBox.warning(self, self._tr("无法重置裁剪框"), str(exc))

    def _set_decision_controls_enabled(self, enabled):
        for widget in (
            self.accept_button,
            self.reset_button,
            self.keep_button,
            self.pending_button,
            self.items,
        ):
            widget.setEnabled(enabled)

    def _finish_decision_reload(self, next_id, sample_id, value):
        try:
            # Rebuild only after the Qt clicked callback has fully unwound.
            # Destroying QListWidgetItem / pyqtgraph / Shiboken wrappers
            # synchronously inside that callback caused a native GC crash.
            self.reload(next_id)
            self._event_logger(
                "auto_crop_decision_complete",
                sample_id=sample_id,
                decision=value,
            )
        except Exception as exc:
            self._event_logger(
                "auto_crop_decision_reload_failed",
                sample_id=sample_id,
                decision=value,
                error=exc,
            )
            QMessageBox.critical(
                self,
                self._tr("保存裁剪决定失败"),
                str(exc),
            )
        finally:
            self._decision_in_flight = False
            self._set_decision_controls_enabled(True)

    def set_decision(self, value):
        if self.current < 0 or self._decision_in_flight:
            return
        record = self.records[self.current]
        current_index = self.current
        sample_id = record.sample_id
        self._decision_in_flight = True
        self._set_decision_controls_enabled(False)
        self._event_logger(
            "auto_crop_decision_begin",
            sample_id=sample_id,
            decision=value,
        )

        try:
            if value == "accepted":
                self.backend.accept_auto_crop(record)
            elif value == "keep_original":
                self.backend.keep_original_auto_crop(record)
            else:
                self.backend.restore_pending_auto_crop(record)

            self.changed()
            next_id = None
            if self.records:
                next_index = min(current_index + 1, len(self.records) - 1)
                next_id = self.records[next_index].sample_id
        except Exception as exc:
            self._event_logger(
                "auto_crop_decision_failed",
                sample_id=sample_id,
                decision=value,
                error=exc,
            )
            self._decision_in_flight = False
            self._set_decision_controls_enabled(True)
            QMessageBox.critical(
                self,
                self._tr("保存裁剪决定失败"),
                str(exc),
            )
            return

        QTimer.singleShot(
            0,
            lambda next_id=next_id, sample_id=sample_id, value=value:
                self._finish_decision_reload(next_id, sample_id, value),
        )

    def toggle_theme(self):
        if not self._fluent:
            return
        if self._theme_controller is not None:
            self._theme_controller.toggle()
            return
        new_theme = "dark" if self._preferred_theme != "dark" else "light"
        type(self)._preferred_theme = new_theme
        self.apply_theme(new_theme)

    def apply_theme(self, theme):
        self._preferred_theme = "dark" if theme == "dark" else "light"
        dark = self._preferred_theme == "dark"
        if self._fluent:
            self._fluent["setTheme"](
                self._fluent["Theme"].DARK if dark else self._fluent["Theme"].LIGHT
            )
            if self.theme_button is not None:
                self.theme_button.setIcon(
                    self._fluent["FluentIcon"].BRIGHTNESS
                    if dark
                    else self._fluent["FluentIcon"].QUIET_HOURS
                )
                self._update_theme_tooltip()

        self.roi_preview.set_theme(dark)
        self._apply_filmstrip_state_colors()

        # SimpleCardWidget uses a translucent animated background.  When it is
        # embedded in a plain QDialog (rather than FluentWindow), explicitly
        # synchronize its normal brush to the upstream light/dark values so
        # scoped Dark does not leave light-gray cards behind.
        if self._fluent:
            card_color = QColor(255, 255, 255, 13 if dark else 170)
            for card in (
                self.roi_card,
                self.inspector_card,
                self.filmstrip_card,
            ):
                if hasattr(card, "setBackgroundColor"):
                    card.setBackgroundColor(card_color)
                card.update()

        if dark:
            self.setStyleSheet(
                "QDialog#AutoCropReviewDialog { background:#202020; color:#f2f2f2; }"
                "QLabel#AutoCropCropPreview { background:#171717; "
                "border:1px solid #3a3a3a; border-radius:6px; }"
                "QListWidget#AutoCropFilmstrip { background:transparent; "
                "border:none; outline:none; color:#f2f2f2; }"
                "QListWidget#AutoCropFilmstrip::item { border:1px solid transparent; "
                "border-radius:6px; padding:3px; }"
                "QListWidget#AutoCropFilmstrip::item:hover { "
                "background:rgba(255,255,255,18); }"
                "QListWidget#AutoCropFilmstrip::item:selected { "
                "border:2px solid #60cdff; }"
                "QListWidget#AutoCropFilmstrip QScrollBar:vertical { "
                "background:#202020; width:10px; margin:2px 1px 2px 1px; "
                "border:none; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::handle:vertical { "
                "background:#686868; min-height:28px; border-radius:5px; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::handle:vertical:hover { "
                "background:#858585; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::add-line:vertical, "
                "QListWidget#AutoCropFilmstrip QScrollBar::sub-line:vertical { "
                "height:0px; background:transparent; border:none; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::add-page:vertical, "
                "QListWidget#AutoCropFilmstrip QScrollBar::sub-page:vertical { "
                "background:transparent; }"
                "QSplitter#AutoCropWorkSplitter::handle:horizontal, "
                "QSplitter#AutoCropMainSplitter::handle:vertical { "
                "background:rgba(255,255,255,22); border-radius:3px; margin:1px; }"
                "QSplitter#AutoCropWorkSplitter::handle:horizontal:hover, "
                "QSplitter#AutoCropMainSplitter::handle:vertical:hover { "
                "background:rgba(96,205,255,150); }"
            )
        else:
            self.setStyleSheet(
                "QDialog#AutoCropReviewDialog { background:#f7f8fa; color:#202020; }"
                "QLabel#AutoCropCropPreview { background:#f1f3f5; "
                "border:1px solid #e0e3e7; border-radius:6px; }"
                "QListWidget#AutoCropFilmstrip { background:transparent; "
                "border:none; outline:none; color:#202020; }"
                "QListWidget#AutoCropFilmstrip::item { border:1px solid transparent; "
                "border-radius:6px; padding:3px; }"
                "QListWidget#AutoCropFilmstrip::item:hover { "
                "background:rgba(0,0,0,10); }"
                "QListWidget#AutoCropFilmstrip::item:selected { "
                "border:2px solid #0078d4; }"
                "QListWidget#AutoCropFilmstrip QScrollBar:vertical { "
                "background:#f3f3f3; width:10px; margin:2px 1px 2px 1px; "
                "border:none; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::handle:vertical { "
                "background:#b7b7b7; min-height:28px; border-radius:5px; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::handle:vertical:hover { "
                "background:#969696; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::add-line:vertical, "
                "QListWidget#AutoCropFilmstrip QScrollBar::sub-line:vertical { "
                "height:0px; background:transparent; border:none; }"
                "QListWidget#AutoCropFilmstrip QScrollBar::add-page:vertical, "
                "QListWidget#AutoCropFilmstrip QScrollBar::sub-page:vertical { "
                "background:transparent; }"
                "QSplitter#AutoCropWorkSplitter::handle:horizontal, "
                "QSplitter#AutoCropMainSplitter::handle:vertical { "
                "background:rgba(0,0,0,22); border-radius:3px; margin:1px; }"
                "QSplitter#AutoCropWorkSplitter::handle:horizontal:hover, "
                "QSplitter#AutoCropMainSplitter::handle:vertical:hover { "
                "background:rgba(0,120,212,135); }"
            )

        if self._fluent:
            placeholder = self.placeholder_icon()
            for row in range(self.items.count()):
                item = self.items.item(row)
                sample_id = item.data(Qt.UserRole)
                item.setIcon(self.thumb_icons.get(sample_id, placeholder))

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        self.thumb_generation += 1
        for thread in list(self.thumb_threads):
            thread.requestInterruption()
        for thread in list(self.thumb_threads):
            thread.wait(1500)
        if self._fluent and self._theme_controller is None:
            self._fluent["setTheme"](
                self._fluent["Theme"].DARK
                if self._initial_global_dark
                else self._fluent["Theme"].LIGHT
            )

    def done(self, result):
        self._cleanup()
        super().done(result)

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)
