"""Visual-only real-Qt Settings layout candidate for v0.4.

No production src/ files are changed. The prototype preserves the already
implemented Settings semantics from PR #110 while testing hierarchy, spacing
and Fluent/native component reuse before production visual acceptance.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QSize
from PySide6.QtTest import QTest
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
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
    SwitchButton,
    Theme,
    setTheme,
)


ACCENT = "#0f6cbd"


class SettingRow(SimpleCardWidget):
    def __init__(self, title: str, description: str, control: QWidget, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(18)

        text = QVBoxLayout()
        text.setSpacing(3)
        self.title_label = StrongBodyLabel(title)
        self.description_label = CaptionLabel(description)
        self.description_label.setWordWrap(True)
        text.addWidget(self.title_label)
        text.addWidget(self.description_label)
        row.addLayout(text, 1)

        control.setMinimumWidth(190)
        row.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)


class SettingsPrototype(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("SettingsPrototype")
        self.resize(1180, 760)
        self._theme = "light"
        self._theme_rows = []
        self._theme_captions = []
        self._theme_cards = []
        self._build()
        self.apply_theme("light")

    def _build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(20)

        nav_card = SimpleCardWidget()
        self.nav_card = nav_card
        self._theme_cards.append(nav_card)
        nav_card.setFixedWidth(220)
        nav = QVBoxLayout(nav_card)
        nav.setContentsMargins(14, 16, 14, 16)
        nav.setSpacing(10)

        title = StrongBodyLabel("设置")
        title.setStyleSheet("font-size:22px;font-weight:700;")
        nav.addWidget(title)

        version = CaptionLabel("Face LoRA Dataset Selector · v0.4.0")
        version.setWordWrap(True)
        self.version_label = version
        self._theme_captions.append(version)
        nav.addWidget(version)

        self.nav = QListWidget()
        self.nav.setObjectName("SettingsNavigation")
        self.nav.setSpacing(4)
        for text in ("常规", "性能与分析", "软件更新"):
            item = QListWidgetItem(text)
            item.setSizeHint(QSize(180, 44))
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)
        nav.addWidget(self.nav)
        nav.addStretch(1)

        note = CaptionLabel("设置保存在应用配置中，不写入数据集。")
        note.setWordWrap(True)
        self.note_label = note
        self._theme_captions.append(note)
        nav.addWidget(note)

        root.addWidget(nav_card)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._general_page())
        self.stack.addWidget(self._performance_page())
        self.stack.addWidget(self._updates_page())
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.currentRowChanged.connect(
            lambda _index: self.apply_theme(self._theme)
        )
        root.addWidget(self.stack, 1)

    def _page_shell(self, title: str, subtitle: str):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(12)

        heading = StrongBodyLabel(title)
        heading.setStyleSheet("font-size:24px;font-weight:700;")
        layout.addWidget(heading)

        sub = CaptionLabel(subtitle)
        sub.setWordWrap(True)
        self._theme_captions.append(sub)
        layout.addWidget(sub)
        return page, layout

    def _setting_row(self, title, description, control):
        row = SettingRow(title, description, control)
        self._theme_rows.append(row)
        self._theme_cards.append(row)
        return row

    def _general_page(self):
        page, layout = self._page_shell(
            "常规",
            "只放全局、稳定、低频的应用设置；复核窗口主题和界面语言不再占用主工作区。",
        )

        theme = ComboBox()
        theme.addItems(["浅色", "深色"])
        theme.setCurrentText("深色")
        layout.addWidget(
            self._setting_row(
                "复核窗口主题",
                "应用于 Auto Crop、Composite Split、Duplicate Review 等复核窗口；不强制重做主界面主题。",
                theme,
            )
        )

        language = ComboBox()
        language.addItems(["简体中文", "English"])
        language.setCurrentText("简体中文")
        layout.addWidget(
            self._setting_row(
                "界面语言",
                "立即同步支持运行时语言切换的界面，并继续使用现有 i18n 基础设施。",
                language,
            )
        )
        layout.addStretch(1)
        return page

    def _performance_page(self):
        page, layout = self._page_shell(
            "性能与分析",
            "把会影响推理会话或后台分析节奏的设置集中在一起，不与视觉偏好混放。",
        )

        device = ComboBox()
        device.addItems(["自动", "优先 GPU", "仅 CPU"])
        device.setCurrentText("优先 GPU")
        layout.addWidget(
            self._setting_row(
                "推理设备",
                "自动优先可用 GPU；GPU 路径失败时仍保持 CPU 回退。修改后只影响新建推理会话。",
                device,
            )
        )

        scan = SwitchButton()
        scan.setOffText("关闭")
        scan.setOnText("开启")
        scan.setChecked(True)
        layout.addWidget(
            self._setting_row(
                "后台预扫描",
                "完成数据集分析后，低优先级预扫描组合图拆分和裁剪候选；关闭不会影响手动复核。",
                scan,
            )
        )

        info = SimpleCardWidget()
        self._theme_cards.append(info)
        box = QVBoxLayout(info)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(4)
        box.addWidget(StrongBodyLabel("当前运行策略"))
        label = CaptionLabel("优先 GPU · CPU 回退开启 · 后台预扫描开启")
        self._theme_captions.append(label)
        box.addWidget(label)
        layout.addWidget(info)
        layout.addStretch(1)
        return page

    def _updates_page(self):
        page, layout = self._page_shell(
            "软件更新",
            "只检测官方稳定版；增量包必须匹配当前版本并通过 SHA-256 与文件清单校验。",
        )

        status = SimpleCardWidget()
        self._theme_cards.append(status)
        box = QVBoxLayout(status)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(8)

        head = QHBoxLayout()
        head.addWidget(StrongBodyLabel("发现可用稳定版"))
        head.addStretch(1)
        badge = QLabel("v0.4.1")
        badge.setObjectName("VersionBadge")
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(72, 28)
        head.addWidget(badge)
        box.addLayout(head)

        current = CaptionLabel("当前版本  v0.4.0    →    稳定版  v0.4.1")
        self._theme_captions.append(current)
        box.addWidget(current)

        delta = BodyLabel("增量更新 · 33.4 MiB")
        delta.setStyleSheet("font-size:16px;font-weight:600;")
        box.addWidget(delta)

        note = CaptionLabel(
            "没有兼容增量包时只提示，不会静默回退下载完整 Portable；用户数据、模型缓存和设置不参与替换。"
        )
        note.setWordWrap(True)
        self._theme_captions.append(note)
        box.addWidget(note)
        layout.addWidget(status)

        auto = SwitchButton()
        auto.setOffText("关闭")
        auto.setOnText("开启")
        auto.setChecked(True)
        layout.addWidget(
            self._setting_row(
                "自动检查稳定版",
                "默认仅检查版本元数据，不自动下载。实际下载与安装必须由用户明确点击。",
                auto,
            )
        )

        actions = SimpleCardWidget()
        self._theme_cards.append(actions)
        row = QHBoxLayout(actions)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(10)

        check = PushButton("检查更新")
        check.setMinimumHeight(40)
        row.addWidget(check)
        row.addStretch(1)

        install = PrimaryPushButton("一键增量更新并重启")
        install.setMinimumWidth(210)
        install.setMinimumHeight(40)
        row.addWidget(install)
        layout.addWidget(actions)
        layout.addStretch(1)
        return page

    def apply_theme(self, theme):
        self._theme = "dark" if theme == "dark" else "light"
        dark = self._theme == "dark"
        setTheme(Theme.DARK if dark else Theme.LIGHT)

        bg = "#202020" if dark else "#f5f7fa"
        fg = "#f2f2f2" if dark else "#1f2328"
        muted = "#b6bdc6" if dark else "#697582"
        muted_soft = "#9da5af" if dark else "#8a929d"
        nav_hover = "rgba(255,255,255,18)" if dark else "#eef3f8"
        nav_selected = "rgba(96,205,255,28)" if dark else "#e6f1fb"
        nav_selected_fg = "#60cdff" if dark else "#0f6cbd"
        badge_bg = "rgba(96,205,255,24)" if dark else "#e6f1fb"
        badge_border = "#3c7187" if dark else "#b7d6f0"
        badge_fg = "#78d7ff" if dark else "#0f6cbd"

        for caption in self._theme_captions:
            caption.setStyleSheet(f"color:{muted};")
        self.note_label.setStyleSheet(f"color:{muted_soft};")

        card_color = __import__("PySide6.QtGui", fromlist=["QColor"]).QColor(
            255, 255, 255, 13 if dark else 170
        )
        for card in self._theme_cards:
            if hasattr(card, "setBackgroundColor"):
                card.setBackgroundColor(card_color)
            card.update()

        self.setStyleSheet(
            f"QWidget#SettingsPrototype{{background:{bg};color:{fg};}}"
            "QListWidget#SettingsNavigation{background:transparent;border:none;outline:none;padding-top:8px;}"
            f"QListWidget#SettingsNavigation::item{{height:44px;border-radius:8px;padding-left:12px;margin:2px 0;color:{fg};}}"
            f"QListWidget#SettingsNavigation::item:hover{{background:{nav_hover};}}"
            f"QListWidget#SettingsNavigation::item:selected{{background:{nav_selected};color:{nav_selected_fg};font-weight:700;}}"
            f"QLabel#VersionBadge{{background:{badge_bg};color:{badge_fg};border:1px solid {badge_border};border-radius:14px;font-weight:700;}}"
        )



def pump(app, count=8):
    for _ in range(count):
        app.processEvents()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    font_path = os.environ.get("SETTINGS_PROTOTYPE_FONT")
    if font_path and Path(font_path).exists():
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))

    widget = SettingsPrototype()
    widget.show()
    pump(app)

    names = ["general", "performance", "updates"]
    for theme in ("light", "dark"):
        widget.apply_theme(theme)
        pump(app)
        # QFluentWidgets card backgrounds animate between themes. Let the
        # transition finish before taking visual evidence; processEvents()
        # alone advances the queue but not enough wall-clock time.
        QTest.qWait(260)
        pump(app)
        for index, name in enumerate(names):
            widget.nav.setCurrentRow(index)
            widget.apply_theme(theme)
            QTest.qWait(120)
            pump(app, 12)
            path = args.out / f"settings_layout_candidate_{theme}_{name}.png"
            assert widget.grab().save(str(path)), path
            print(path)

    widget.close()
    pump(app)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
