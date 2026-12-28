"""Real-Qt render matrix for the actual v0.4 SettingsPage widget."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFont, QFontDatabase, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
QT_UI = ROOT / "src" / "ui" / "qt"
sys.path.insert(0, str(QT_UI))

import modern_theme
import settings_page


def pump(app, count=8):
    for _ in range(count):
        app.processEvents()


def render(out_dir: Path):
    app = QApplication.instance() or QApplication([])

    font_path = os.environ.get("SETTINGS_VISUAL_FONT")
    if font_path and Path(font_path).exists():
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))

    controller = modern_theme.ModernThemeController("light")
    page = settings_page.SettingsPage(
        auto_check=True,
        version="v0.4.0",
        inference_device="gpu",
        background_enrichment=True,
        theme="light",
        theme_controller=controller,
    )
    page.resize(1180, 760)
    page.show()
    pump(app)

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = []

    states = [
        ("general", 0),
        ("performance", 1),
        ("updates_available", 2),
    ]
    for theme in ("light", "dark"):
        controller.set_preference(theme)
        QTest.qWait(280)
        pump(app)
        window_lightness = app.palette().color(QPalette.Window).lightness()
        if theme == "light":
            assert window_lightness >= 180, window_lightness
        else:
            assert window_lightness < 128, window_lightness
        page.updates.set_status(
            "available", latest="v0.4.1", download_bytes=35_000_000
        )
        for name, index in states:
            page.navigation.setCurrentRow(index)
            # Stacked pages and Fluent cards can repaint after becoming visible.
            QTest.qWait(140)
            page.apply_theme(controller.resolved)
            pump(app, 12)
            target = out_dir / f"settings_{theme}_{name}.png"
            assert page.grab().save(str(target)), target
            outputs.append(target)

    page.close()
    pump(app)
    for item in outputs:
        print(item)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    render(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
