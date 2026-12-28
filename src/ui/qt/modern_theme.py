"""Shared theme preference for modernized Qt surfaces.

Persistence belongs to application.settings.AppSettings.  This QObject only
turns the single system/light/dark preference into a resolved light/dark
presentation state and notifies modern UI surfaces.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

THEME_PREFERENCES = ("system", "light", "dark")


def normalize_theme_preference(value):
    value = str(value or "system").lower()
    return value if value in THEME_PREFERENCES else "system"


def _system_is_dark():
    app = QApplication.instance()
    if app is None:
        return False

    # Qt 6.5+ exposes the OS color scheme directly.  Keep the palette fallback
    # for older supported Qt builds and headless tests.
    try:
        hints = app.styleHints()
        scheme = hints.colorScheme()
        name = getattr(scheme, "name", "")
        if name:
            return str(name).lower() == "dark"
        value = int(scheme)
        # Qt.ColorScheme.Dark is 2 in supported Qt 6 builds.
        if value in (1, 2):
            return value == 2
    except Exception:
        pass

    try:
        return app.palette().color(QPalette.Window).lightness() < 128
    except Exception:
        return False


def _apply_fluent_theme(resolved):
    """Keep QFluentWidgets on the same resolved theme when it is installed."""
    try:
        from qfluentwidgets import Theme, setTheme
    except ImportError:
        return
    setTheme(Theme.DARK if resolved == "dark" else Theme.LIGHT)


def _apply_qt_palette(resolved):
    """Keep legacy/plain Qt widgets on the same resolved theme.

    The v0.4 shell mixes Fluent widgets with older native Qt controls.  Fluent's
    global theme does not update QApplication.palette(), so a light switch on a
    dark Windows session otherwise leaves the main shell and plain QWidget
    surfaces dark.
    """
    app = QApplication.instance()
    if app is None:
        return
    dark = resolved == "dark"
    palette = QPalette()
    colors = (
        {
            QPalette.Window: "#202020",
            QPalette.WindowText: "#f2f2f2",
            QPalette.Base: "#191919",
            QPalette.AlternateBase: "#252525",
            QPalette.ToolTipBase: "#2b2b2b",
            QPalette.ToolTipText: "#f2f2f2",
            QPalette.Text: "#f2f2f2",
            QPalette.Button: "#2b2b2b",
            QPalette.ButtonText: "#f2f2f2",
            QPalette.BrightText: "#ffffff",
            QPalette.Highlight: "#0f6cbd",
            QPalette.HighlightedText: "#ffffff",
            QPalette.PlaceholderText: "#9da5af",
        }
        if dark
        else {
            QPalette.Window: "#f5f7fa",
            QPalette.WindowText: "#1f2328",
            QPalette.Base: "#ffffff",
            QPalette.AlternateBase: "#f1f4f7",
            QPalette.ToolTipBase: "#ffffff",
            QPalette.ToolTipText: "#1f2328",
            QPalette.Text: "#1f2328",
            QPalette.Button: "#f3f5f7",
            QPalette.ButtonText: "#1f2328",
            QPalette.BrightText: "#000000",
            QPalette.Highlight: "#0f6cbd",
            QPalette.HighlightedText: "#ffffff",
            QPalette.PlaceholderText: "#697582",
        }
    )
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    palette.setColor(
        QPalette.Disabled,
        QPalette.Text,
        QColor("#71767d" if dark else "#8a929d"),
    )
    palette.setColor(
        QPalette.Disabled,
        QPalette.ButtonText,
        QColor("#71767d" if dark else "#8a929d"),
    )
    app.setPalette(palette)


class ModernThemeController(QObject):
    """One runtime theme source for all modernized UI surfaces."""

    preference_changed = Signal(str)
    resolved_changed = Signal(str)

    def __init__(self, preference="system", parent=None):
        super().__init__(parent)
        self._preference = normalize_theme_preference(preference)
        self._system_dark = _system_is_dark()
        self._resolved = self._resolve()
        self._connect_system_scheme()
        _apply_fluent_theme(self._resolved)
        _apply_qt_palette(self._resolved)

    @property
    def preference(self):
        return self._preference

    @property
    def resolved(self):
        return self._resolved

    @property
    def dark(self):
        return self._resolved == "dark"

    def _resolve(self):
        if self._preference in ("light", "dark"):
            return self._preference
        return "dark" if self._system_dark else "light"

    def _connect_system_scheme(self):
        app = QApplication.instance()
        if app is None:
            return
        try:
            signal = app.styleHints().colorSchemeChanged
            signal.connect(self._system_scheme_changed)
        except Exception:
            pass

    def _system_scheme_changed(self, *_):
        self._system_dark = _system_is_dark()
        if self._preference == "system":
            self._refresh_resolved()

    def _refresh_resolved(self):
        resolved = self._resolve()
        _apply_fluent_theme(resolved)
        _apply_qt_palette(resolved)
        if resolved == self._resolved:
            return
        self._resolved = resolved
        self.resolved_changed.emit(resolved)

    def set_preference(self, preference):
        preference = normalize_theme_preference(preference)
        changed = preference != self._preference
        self._preference = preference
        self._refresh_resolved()
        if changed:
            self.preference_changed.emit(preference)
        return self._resolved

    def toggle(self):
        # A quick toggle intentionally becomes an explicit preference.  This
        # avoids a review window silently disagreeing with Settings.
        return self.set_preference("light" if self.dark else "dark")

    def refresh_system(self):
        """Re-resolve system mode after an external OS/theme change."""
        self._system_dark = _system_is_dark()
        self._refresh_resolved()
        return self._resolved
