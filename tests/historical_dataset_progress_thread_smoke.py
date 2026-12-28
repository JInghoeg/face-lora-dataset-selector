"""Historical native-crash regression for dataset worker -> GUI progress delivery.

The 2026-10-04 temporary v0.3.0 deployment logged a Windows native access
violation while the dataset worker's refresh/progress path was active. The
current production contract requires every Analyzer signal that touches the
Window/UI to be delivered on the GUI thread through an explicit queued Qt
connection.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

import app


class ProbeWindow(app.Window):
    def __init__(self, events):
        self._probe_events = events
        super().__init__()

    def _backend_status_display(self, message):
        # Called by the production @Slot(str) dataset_status receiver.
        self._probe_events["status_ui_thread"] = threading.get_ident()
        self._probe_events["status_message"] = str(message)
        return super()._backend_status_display(message)

    def set_operation_progress(self, current, total, text):
        # Called by the production @Slot(int, int, str) dataset_progress receiver.
        self._probe_events["progress_ui_thread"] = threading.get_ident()
        self._probe_events["progress"] = (int(current), int(total), str(text))
        return super().set_operation_progress(current, total, text)

qapp = QApplication.instance() or QApplication([])
main_thread = threading.get_ident()
events = {}

original_refresh = app.BACKEND.refresh_dataset

try:
    def fake_refresh(folder, status=None, progress=None, cancelled=None):
        events["worker_thread"] = threading.get_ident()
        assert events["worker_thread"] != main_thread
        if status:
            status("probe-status")
        if progress:
            progress(1, 1, "probe.png")
        return SimpleNamespace(
            records=[],
            had_v3_cache=True,
            changed_count=1,
            added_count=1,
            modified_count=0,
            deleted_count=0,
            unchanged_count=0,
        )

    app.BACKEND.refresh_dataset = fake_refresh

    with tempfile.TemporaryDirectory() as td:
        window = ProbeWindow(events)
        window.folder = Path(td)
        window.start()

        deadline = time.time() + 5.0
        while time.time() < deadline:
            qapp.processEvents()
            if window.thread is None:
                break
            time.sleep(0.01)

        qapp.processEvents()

        assert events.get("worker_thread") not in (None, main_thread), events
        assert events.get("status_ui_thread") == main_thread, events
        assert events.get("progress_ui_thread") == main_thread, events
        assert events.get("status_message") == "probe-status", events
        assert events.get("progress") is not None, events
        assert events["progress"][0:2] == (1, 1), events
        assert "probe.png" in events["progress"][2], events

        window.close()
        qapp.processEvents()
finally:
    app.BACKEND.refresh_dataset = original_refresh

print("Historical dataset progress GUI-thread regression smoke OK")
