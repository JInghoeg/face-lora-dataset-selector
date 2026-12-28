"""Settings: explicit updater actions and one shared modern theme source."""
from __future__ import annotations
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
QT_UI = ROOT / "src" / "ui" / "qt"
sys.path.insert(0, str(QT_UI))

import modern_theme
import settings_page


def test():
    app = QApplication.instance() or QApplication([])
    controller = modern_theme.ModernThemeController("dark")
    page = settings_page.SettingsPage(
        auto_check=True,
        version="v0.4.0",
        inference_device="gpu",
        background_enrichment=False,
        theme="dark",
        theme_controller=controller,
    )
    page.resize(1180, 760)
    page.show()
    app.processEvents()

    signals = []
    page.updates.check_requested.connect(lambda: signals.append("check"))
    page.updates.install_requested.connect(lambda: signals.append("install"))
    page.updates.auto_check_changed.connect(
        lambda value: signals.append(f"auto:{value}")
    )
    assert page.updates.auto_check.isChecked()
    assert not page.updates.install_button.isEnabled()
    assert page.navigation.count() == 3
    assert page.device_combo.currentData() == "gpu"
    assert not page.background_check.isChecked()
    assert page.theme_combo.currentData() == "dark"
    assert controller.preference == "dark"
    assert controller.resolved == "dark"

    settings_events = []
    page.inference_device_changed.connect(
        lambda mode: settings_events.append(("device", mode))
    )
    page.background_enrichment_changed.connect(
        lambda enabled: settings_events.append(("scan", enabled))
    )
    page.theme_changed.connect(
        lambda value: settings_events.append(("theme", value))
    )

    page.navigation.setCurrentRow(1)
    assert page.pages.currentIndex() == 1
    page.device_combo.setCurrentIndex(page.device_combo.findData("cpu"))
    page.background_check.setChecked(True)

    # Settings writes to the same controller immediately.
    page.navigation.setCurrentRow(0)
    page.theme_combo.setCurrentIndex(page.theme_combo.findData("light"))
    assert controller.preference == "light"
    assert controller.resolved == "light"
    assert settings_events == [
        ("device", "cpu"), ("scan", True), ("theme", "light")
    ], settings_events

    # A review-window quick toggle uses the same controller and Settings follows
    # without emitting a second user-intent signal.
    controller.toggle()
    app.processEvents()
    assert controller.preference == "dark"
    assert page.theme_combo.currentData() == "dark"
    assert len(settings_events) == 3

    # Programmatic settings reload does not spuriously reconfigure inference.
    page.set_preferences(
        inference_device="auto",
        background_enrichment=False,
        theme="system",
    )
    assert page.device_combo.currentData() == "auto"
    assert page.theme_combo.currentData() == "system"
    assert controller.preference == "system"
    assert not page.background_check.isChecked()
    assert len(settings_events) == 3

    page.show_updates()
    assert page.pages.currentIndex() == 2
    page.updates.check_button.click()
    assert signals == ["check"], signals
    page.updates.set_status(
        "available", latest="v0.4.1", download_bytes=35_000_000
    )
    app.processEvents()
    assert page.updates.install_button.isEnabled()
    assert "v0.4.1" in page.updates.info_label.text()
    assert "MiB" in page.updates.info_label.text()
    assert signals == ["check"]

    # Only an explicit click may authorize the download/install path.
    page.updates.install_button.click()
    assert signals == ["check", "install"]
    page.updates.set_status("downloading")
    assert not page.updates.install_button.isEnabled()
    assert not page.updates.check_button.isEnabled()
    page.updates.set_status("no_delta", latest="v0.4.2")
    assert not page.updates.install_button.isEnabled()
    assert page.updates.check_button.isEnabled()
    page.updates.auto_check.setChecked(False)
    assert signals[-1] == "auto:False"

    page.close()
    app.processEvents()
    print("Settings: shared theme, appearance and explicit delta update PASS")


if __name__ == "__main__":
    test()
