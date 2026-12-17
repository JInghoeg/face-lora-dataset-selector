"""Settings presentation for the v0.4 modern UI.

Stable release detection, SHA validation, delta downloading and installation
remain application-layer responsibilities.  This module owns only presentation
and user intent signals.
"""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

try:
    from ui.qt.modern_theme import ModernThemeController, normalize_theme_preference
except ImportError:  # standalone smoke/render harness
    from modern_theme import ModernThemeController, normalize_theme_preference


def _tr(source: str) -> str:
    return QCoreApplication.translate("SettingsPage", source)


def _load_fluent():
    try:
        from qfluentwidgets import (
            CaptionLabel,
            ComboBox,
            PrimaryPushButton,
            PushButton,
            SimpleCardWidget,
            StrongBodyLabel,
            SwitchButton,
            TransparentPushButton,
        )
    except ImportError:
        return None
    return {
        "CaptionLabel": CaptionLabel,
        "ComboBox": ComboBox,
        "PrimaryPushButton": PrimaryPushButton,
        "PushButton": PushButton,
        "SimpleCardWidget": SimpleCardWidget,
        "StrongBodyLabel": StrongBodyLabel,
        "SwitchButton": SwitchButton,
        "TransparentPushButton": TransparentPushButton,
    }


def _combo_value(combo):
    value = combo.currentData()
    return "" if value is None else str(value)


def _connect_checked(widget, slot):
    """Bridge native QCheckBox and QFluentWidgets SwitchButton signals."""
    for name in ("toggled", "checkedChanged"):
        signal = getattr(widget, name, None)
        if signal is not None:
            signal.connect(slot)
            return
    raise AttributeError(f"{type(widget).__name__} has no checked-change signal")


class SoftwareUpdateSection(QWidget):
    """Settings-owned update controls; no download happens without a click."""

    check_requested = Signal()
    install_requested = Signal()
    auto_check_changed = Signal(bool)

    def __init__(self, auto_check: bool, version: str, fluent=None, parent=None):
        super().__init__(parent)
        self._fluent = fluent
        self.version = version
        self.latest = ""
        self.download_bytes = None
        self.detail = ""
        self._available = False
        self.state = "unchecked"
        self.cards = []
        self.captions = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        self.status_card = self._card()
        status = QVBoxLayout(self.status_card)
        status.setContentsMargins(18, 16, 18, 16)
        status.setSpacing(8)
        self.status_title = self._strong_label()
        self.status_title.setStyleSheet("font-size:16px;font-weight:700;")
        status.addWidget(self.status_title)
        self.description = self._caption_label()
        self.description.setWordWrap(True)
        status.addWidget(self.description)
        self.version_label = self._caption_label()
        status.addWidget(self.version_label)
        self.info_label = self._caption_label()
        self.info_label.setWordWrap(True)
        status.addWidget(self.info_label)
        outer.addWidget(self.status_card)

        self.auto_card = self._card()
        auto_row = QHBoxLayout(self.auto_card)
        auto_row.setContentsMargins(18, 14, 18, 14)
        auto_row.setSpacing(18)
        auto_text = QVBoxLayout()
        auto_text.setSpacing(3)
        self.auto_title = self._strong_label()
        auto_text.addWidget(self.auto_title)
        self.auto_description = self._caption_label()
        self.auto_description.setWordWrap(True)
        auto_text.addWidget(self.auto_description)
        auto_row.addLayout(auto_text, 1)
        self.auto_check = self._switch()
        self.auto_check.setChecked(bool(auto_check))
        _connect_checked(self.auto_check, self.auto_check_changed.emit)
        auto_row.addWidget(self.auto_check, 0, Qt.AlignRight | Qt.AlignVCenter)
        outer.addWidget(self.auto_card)

        self.actions_card = self._card()
        actions = QHBoxLayout(self.actions_card)
        actions.setContentsMargins(18, 14, 18, 14)
        actions.setSpacing(10)
        self.check_button = self._button("normal")
        self.check_button.setMinimumHeight(40)
        self.check_button.clicked.connect(
            lambda _checked=False: self.check_requested.emit()
        )
        actions.addWidget(self.check_button)
        actions.addStretch(1)
        self.install_button = self._button("primary")
        self.install_button.setMinimumHeight(40)
        self.install_button.setMinimumWidth(210)
        self.install_button.setEnabled(False)
        self.install_button.clicked.connect(
            lambda _checked=False: self.install_requested.emit()
        )
        actions.addWidget(self.install_button)
        outer.addWidget(self.actions_card)

        self.retranslate()

    def _card(self):
        card = (
            self._fluent["SimpleCardWidget"]()
            if self._fluent
            else QFrame()
        )
        card.setObjectName("SettingsCard")
        if not self._fluent:
            card.setFrameShape(QFrame.StyledPanel)
        self.cards.append(card)
        return card

    def _strong_label(self):
        if self._fluent:
            return self._fluent["StrongBodyLabel"]("")
        label = QLabel()
        label.setStyleSheet("font-weight:600;")
        return label

    def _caption_label(self):
        label = self._fluent["CaptionLabel"]("") if self._fluent else QLabel()
        self.captions.append(label)
        return label

    def _switch(self):
        if self._fluent:
            switch = self._fluent["SwitchButton"]()
            switch.setOffText(_tr("关闭"))
            switch.setOnText(_tr("开启"))
            switch.setMinimumWidth(110)
            return switch
        return QCheckBox()

    def _button(self, role):
        if self._fluent:
            cls = (
                self._fluent["PrimaryPushButton"]
                if role == "primary"
                else self._fluent["PushButton"]
            )
            return cls("")
        button = QPushButton()
        button.setProperty("primaryAction", role == "primary")
        return button

    @staticmethod
    def _size(n):
        if n is None:
            return ""
        amount = float(n) / 1024 / 1024
        return f"{amount:.1f} MiB"

    def set_status(
        self,
        state: str,
        *,
        latest: str = "",
        download_bytes=None,
        detail: str = "",
    ):
        self.state = state
        if latest:
            self.latest = latest
        self.download_bytes = download_bytes
        self.detail = detail
        self._available = state == "available"
        self._update_view()

    def _update_view(self):
        if self.state == "available":
            self.status_title.setText(_tr("发现可用稳定版"))
        else:
            self.status_title.setText(_tr("软件更新状态"))

        if self.latest:
            self.version_label.setText(
                _tr("当前版本 {current}    →    稳定版 {latest}").format(
                    current=self.version,
                    latest=self.latest,
                )
            )
        else:
            self.version_label.setText(
                _tr("当前版本 {version}").format(version=self.version)
            )

        text = {
            "unchecked": _tr("尚未检查更新"),
            "checking": _tr("正在检查最新稳定版…"),
            "downloading": _tr("正在下载并校验增量包…"),
            "available": _tr("发现最新稳定版：{version}").format(
                version=self.latest
            ),
            "no_delta": _tr(
                "发现稳定版 {version}，但没有兼容的增量包；不会下载完整包"
            ).format(version=self.latest),
            "current": _tr("已是最新稳定版"),
            "development": _tr("开发测试版不参与稳定版自动更新"),
            "prepared": _tr("更新已准备好，等待安全退出并安装"),
            "error": _tr("检查更新失败：{reason}").format(reason=self.detail),
            "not_due": _tr("已按自动检查间隔跳过重复检查"),
        }.get(self.state, _tr("尚未检查更新"))
        if self.state == "available" and self.download_bytes is not None:
            text += " · " + _tr("增量更新 {size}").format(
                size=self._size(self.download_bytes)
            )
        self.info_label.setText(text)
        self.check_button.setEnabled(
            self.state not in ("checking", "downloading", "prepared")
        )
        self.install_button.setEnabled(self._available)

    def retranslate(self):
        self.description.setText(
            _tr(
                "只检测官方稳定版；增量包必须匹配当前版本并通过 SHA-256 与文件清单校验。"
            )
        )
        self.auto_title.setText(_tr("自动检查稳定版"))
        self.auto_description.setText(
            _tr("默认仅检查版本元数据，不自动下载。实际下载与安装必须由用户明确点击。")
        )
        if self._fluent:
            self.auto_check.setOffText(_tr("关闭"))
            self.auto_check.setOnText(_tr("开启"))
        else:
            self.auto_check.setText(_tr("自动检查稳定版"))
        self.check_button.setText(_tr("检查更新"))
        self.install_button.setText(_tr("一键增量更新并重启"))
        self._update_view()


class SettingsPage(QWidget):
    """Single Settings surface backed by one modern theme preference."""

    inference_device_changed = Signal(str)
    background_enrichment_changed = Signal(bool)
    theme_changed = Signal(str)

    def __init__(
        self,
        auto_check: bool,
        version: str,
        parent=None,
        *,
        inference_device: str = "auto",
        background_enrichment: bool = True,
        theme: str = "system",
        theme_controller=None,
    ):
        super().__init__(parent)
        self.setObjectName("SettingsPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumWidth(700)
        self._fluent = _load_fluent()
        self._owns_theme_controller = theme_controller is None
        self.theme_controller = theme_controller or ModernThemeController(
            theme, self
        )
        self._theme_cards = []
        self._theme_captions = []

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)

        self.nav_card = self._card()
        self.nav_card.setFixedWidth(220)
        nav = QVBoxLayout(self.nav_card)
        nav.setContentsMargins(14, 16, 14, 16)
        nav.setSpacing(10)
        self.nav_title = self._strong_label()
        self.nav_title.setStyleSheet("font-size:22px;font-weight:700;")
        nav.addWidget(self.nav_title)
        self.version_label = self._caption_label()
        self.version_label.setWordWrap(True)
        self._version = version
        nav.addWidget(self.version_label)

        self.navigation = QListWidget()
        self.navigation.setObjectName("SettingsNavigation")
        self.navigation.setSpacing(4)
        for _ in range(3):
            item = QListWidgetItem("")
            item.setSizeHint(QSize(180, 44))
            self.navigation.addItem(item)
        self.navigation.setCurrentRow(0)
        nav.addWidget(self.navigation)
        nav.addStretch(1)
        self.storage_note = self._caption_label()
        self.storage_note.setWordWrap(True)
        nav.addWidget(self.storage_note)
        root.addWidget(self.nav_card)

        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.navigation.currentRowChanged.connect(
            lambda _index: QTimer.singleShot(
                0, lambda: self.apply_theme(self.theme_controller.resolved)
            )
        )

        self.general, general_content = self._page()
        self.compute, compute_content = self._page()
        self.updates_page, updates_content = self._page()

        self.theme_combo = self._combo()
        self.theme_combo.setObjectName("SettingsTheme")
        self.theme_combo.setMinimumWidth(190)
        for mode in ("system", "light", "dark"):
            self.theme_combo.addItem("", userData=mode)
        self.theme_label, self.theme_description = self._add_setting(
            general_content,
            self._tr_key("新版界面主题"),
            self._tr_key(
                "统一控制 Settings、Auto Crop、Composite Split、Duplicate Review 与 Text Cleanup；旧主界面将在后续 UI 更新时接入同一接口。"
            ),
            self.theme_combo,
        )

        self.language_combo = self._combo()
        self.language_combo.setObjectName("SettingsLanguage")
        self.language_combo.setMinimumWidth(190)
        self.language_label, self.language_description = self._add_setting(
            general_content,
            self._tr_key("界面语言"),
            self._tr_key("支持运行时切换的新版界面与主界面语言立即同步。"),
            self.language_combo,
        )
        general_content.addStretch(1)

        self.device_combo = self._combo()
        self.device_combo.setObjectName("SettingsInferenceDevice")
        self.device_combo.setMinimumWidth(190)
        for value in ("auto", "gpu", "cpu"):
            self.device_combo.addItem("", userData=value)
        self.device_label, self.device_description = self._add_setting(
            compute_content,
            self._tr_key("推理设备"),
            self._tr_key(
                "自动优先可用 GPU；GPU 模式允许 CPU 回退。修改后仅影响新建推理会话。"
            ),
            self.device_combo,
        )

        self.background_check = self._switch()
        self.background_check.setObjectName("SettingsBackgroundScan")
        self.background_check.setMinimumWidth(110)
        self.background_label, self.background_description = self._add_setting(
            compute_content,
            self._tr_key("后台预扫描"),
            self._tr_key(
                "完成数据集分析后，低优先级预扫描组合图拆分和裁剪候选；关闭不影响手动复核。"
            ),
            self.background_check,
        )

        self.strategy_card = self._card()
        strategy = QVBoxLayout(self.strategy_card)
        strategy.setContentsMargins(18, 14, 18, 14)
        strategy.setSpacing(4)
        self.strategy_title = self._strong_label()
        self.strategy_value = self._caption_label()
        strategy.addWidget(self.strategy_title)
        strategy.addWidget(self.strategy_value)
        compute_content.addWidget(self.strategy_card)
        compute_content.addStretch(1)

        self.updates = SoftwareUpdateSection(
            auto_check, version, fluent=self._fluent
        )
        self._theme_cards.extend(self.updates.cards)
        self._theme_captions.extend(self.updates.captions)
        updates_content.addWidget(self.updates)
        updates_content.addStretch(1)

        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        _connect_checked(
            self.background_check, self.background_enrichment_changed.emit
        )
        _connect_checked(
            self.background_check, lambda _checked: self._update_strategy_text()
        )

        self.theme_controller.preference_changed.connect(
            self._sync_theme_preference
        )
        self.theme_controller.resolved_changed.connect(self.apply_theme)

        self.set_preferences(
            inference_device=inference_device,
            background_enrichment=background_enrichment,
            theme=theme,
        )
        self.navigation.setCurrentRow(0)
        self.retranslate()
        self.apply_theme(self.theme_controller.resolved)

    def _tr_key(self, source):
        # Store source strings so retranslate() can refresh row text in-place.
        return source

    def _card(self):
        card = (
            self._fluent["SimpleCardWidget"]()
            if self._fluent
            else QFrame()
        )
        card.setObjectName("SettingsCard")
        if not self._fluent:
            card.setFrameShape(QFrame.StyledPanel)
        self._theme_cards.append(card)
        return card

    def _strong_label(self):
        if self._fluent:
            return self._fluent["StrongBodyLabel"]("")
        label = QLabel()
        label.setStyleSheet("font-weight:600;")
        return label

    def _caption_label(self):
        label = self._fluent["CaptionLabel"]("") if self._fluent else QLabel()
        self._theme_captions.append(label)
        return label

    def _combo(self):
        return self._fluent["ComboBox"]() if self._fluent else QComboBox()

    def _switch(self):
        if self._fluent:
            switch = self._fluent["SwitchButton"]()
            switch.setOffText(_tr("关闭"))
            switch.setOnText(_tr("开启"))
            return switch
        return QCheckBox()

    def _page(self):
        page = QWidget()
        page.setAttribute(Qt.WA_StyledBackground, True)
        content = QVBoxLayout(page)
        content.setContentsMargins(0, 2, 0, 0)
        content.setSpacing(12)
        heading = self._strong_label()
        heading.setStyleSheet("font-size:24px;font-weight:700;")
        content.addWidget(heading)
        subtitle = self._caption_label()
        subtitle.setWordWrap(True)
        content.addWidget(subtitle)
        self.pages.addWidget(page)
        if not hasattr(self, "_page_headers"):
            self._page_headers = []
            self._page_subtitles = []
        self._page_headers.append(heading)
        self._page_subtitles.append(subtitle)
        return page, content

    def _add_setting(self, content, title_source, description_source, widget):
        card = self._card()
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(18)
        text = QVBoxLayout()
        text.setSpacing(3)
        title = self._strong_label()
        title.setProperty("settingsSource", title_source)
        description = self._caption_label()
        description.setProperty("settingsSource", description_source)
        description.setWordWrap(True)
        text.addWidget(title)
        text.addWidget(description)
        row.addLayout(text, 1)
        row.addWidget(widget, 0, Qt.AlignRight | Qt.AlignVCenter)
        content.addWidget(card)
        return title, description

    def _on_device_changed(self, _index):
        self.inference_device_changed.emit(_combo_value(self.device_combo))
        self._update_strategy_text()

    def _on_theme_changed(self, _index):
        preference = normalize_theme_preference(
            _combo_value(self.theme_combo)
        )
        self.theme_controller.set_preference(preference)
        self.theme_changed.emit(preference)

    def _sync_theme_preference(self, preference):
        index = self.theme_combo.findData(preference)
        if index >= 0 and index != self.theme_combo.currentIndex():
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(index)
            self.theme_combo.blockSignals(False)

    def set_preferences(
        self, *, inference_device, background_enrichment, theme
    ):
        for combo, value in (
            (self.device_combo, inference_device),
            (self.theme_combo, normalize_theme_preference(theme)),
        ):
            combo.blockSignals(True)
            index = combo.findData(value)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        self.background_check.blockSignals(True)
        self.background_check.setChecked(bool(background_enrichment))
        self.background_check.blockSignals(False)
        if self.theme_controller.preference != normalize_theme_preference(theme):
            self.theme_controller.set_preference(theme)
        self._update_strategy_text()

    def show_updates(self):
        self.navigation.setCurrentRow(2)
        self.updates.setFocus()

    def _update_strategy_text(self):
        if not hasattr(self, "strategy_value"):
            return
        device = _combo_value(self.device_combo)
        device_text = {
            "auto": _tr("自动"),
            "gpu": _tr("优先 GPU"),
            "cpu": _tr("仅 CPU"),
        }.get(device, _tr("自动"))
        scan = _tr("开启") if self.background_check.isChecked() else _tr("关闭")
        self.strategy_value.setText(
            _tr("{device} · CPU 回退 · 后台预扫描 {scan}").format(
                device=device_text,
                scan=scan,
            )
        )

    def apply_theme(self, resolved):
        dark = resolved == "dark"
        bg = "#202020" if dark else "#f5f7fa"
        fg = "#f2f2f2" if dark else "#1f2328"
        muted = "#b6bdc6" if dark else "#697582"
        muted_soft = "#9da5af" if dark else "#8a929d"
        nav_hover = "rgba(255,255,255,18)" if dark else "#eef3f8"
        nav_selected = "rgba(96,205,255,28)" if dark else "#e6f1fb"
        nav_selected_fg = "#60cdff" if dark else "#0f6cbd"

        for caption in self._theme_captions:
            caption.setStyleSheet(f"color:{muted};")
        self.storage_note.setStyleSheet(f"color:{muted_soft};")

        if self._fluent:
            card_color = QColor(255, 255, 255, 13 if dark else 170)
            for card in self._theme_cards:
                if hasattr(card, "setBackgroundColor"):
                    card.setBackgroundColor(card_color)
                card.update()

        self.setStyleSheet(
            f"QWidget#SettingsPage{{background:{bg};color:{fg};}}"
            "QListWidget#SettingsNavigation{background:transparent;border:none;"
            "outline:none;padding-top:8px;}"
            f"QListWidget#SettingsNavigation::item{{height:44px;border-radius:8px;"
            f"padding-left:12px;margin:2px 0;color:{fg};}}"
            f"QListWidget#SettingsNavigation::item:hover{{background:{nav_hover};}}"
            f"QListWidget#SettingsNavigation::item:selected{{background:{nav_selected};"
            f"color:{nav_selected_fg};font-weight:700;}}"
            "QFrame#SettingsCard{border:1px solid palette(mid);border-radius:10px;}"
            "QPushButton[primaryAction='true']{background:#0f6cbd;color:white;"
            "font-weight:600;}"
        )

    def retranslate(self):
        nav_labels = (_tr("常规"), _tr("性能与分析"), _tr("软件更新"))
        page_subtitles = (
            _tr(
                "全局、稳定、低频的应用设置；新版界面统一使用同一主题偏好。"
            ),
            _tr(
                "影响推理会话或后台分析节奏的设置集中在这里，不与视觉偏好混放。"
            ),
            _tr(
                "稳定版更新只使用经过校验的兼容增量包，不静默下载完整 Portable。"
            ),
        )
        for index, label in enumerate(nav_labels):
            self.navigation.item(index).setText(label)
            self._page_headers[index].setText(label)
            self._page_subtitles[index].setText(page_subtitles[index])

        self.nav_title.setText(_tr("设置"))
        self.version_label.setText(
            _tr("Face LoRA Dataset Selector · {version}").format(
                version=self._version
            )
        )
        self.storage_note.setText(
            _tr("设置保存在应用配置中，不写入数据集。")
        )

        for label in (
            self.theme_label,
            self.theme_description,
            self.language_label,
            self.language_description,
            self.device_label,
            self.device_description,
            self.background_label,
            self.background_description,
        ):
            source = label.property("settingsSource")
            if source:
                label.setText(_tr(str(source)))

        for index, label in enumerate(("跟随系统", "浅色", "深色")):
            self.theme_combo.setItemText(index, _tr(label))
        for index, label in enumerate(("自动", "优先 GPU", "仅 CPU")):
            self.device_combo.setItemText(index, _tr(label))

        if self._fluent:
            self.background_check.setOffText(_tr("关闭"))
            self.background_check.setOnText(_tr("开启"))
        else:
            self.background_check.setText(_tr("后台预扫描"))

        self.strategy_title.setText(_tr("当前运行策略"))
        self._update_strategy_text()
        self.updates.retranslate()

    def changeEvent(self, event):
        if event.type() == QEvent.LanguageChange and hasattr(
            self, "navigation"
        ):
            self.retranslate()
        super().changeEvent(event)
