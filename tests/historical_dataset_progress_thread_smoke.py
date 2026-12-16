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

    def dataset_status(self, message):
        self._probe_events["status_thread"] = threading.get_ident()
        self._probe_events["status_message"] = str(message)

    def dataset_progress(self, current, total, name):
        self._probe_events["progress_thread"] = threading.get_ident()
        self._probe_events["progress"] = (int(current), int(total), str(name))

    def done(self, records):
        self._probe_events["done_thread"] = threading.get_ident()
        self._probe_events["done_records"] = list(records)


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
            if (
                "done_thread" in events
                and window.thread is None
            ):
                break
            time.sleep(0.01)

        qapp.processEvents()

        assert events.get("worker_thread") not in (None, main_thread), events
        assert events.get("status_thread") == main_thread, events
        assert events.get("progress_thread") == main_thread, events
        assert events.get("done_thread") == main_thread, events
        assert events.get("status_message") == "probe-status", events
        assert events.get("progress") == (1, 1, "probe.png"), events

        window.close()
        qapp.processEvents()
finally:
    app.BACKEND.refresh_dataset = original_refresh

print("Historical dataset progress GUI-thread regression smoke OK")
