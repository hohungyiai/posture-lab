"""The shared detector is never called from two threads at once (#7 review)."""

from __future__ import annotations

import threading
import time

import numpy as np

from backend.pose import detector as detector_module
from backend.pose.detector import PersonBox, SerialisedDetector


class OverlapRecorder:
    name = "overlap_recorder"

    def __init__(self) -> None:
        self.active = 0
        self.most_at_once = 0
        self._count_lock = threading.Lock()

    def detect(self, rgb: np.ndarray) -> list[PersonBox]:
        with self._count_lock:
            self.active += 1
            self.most_at_once = max(self.most_at_once, self.active)
        time.sleep(0.05)
        with self._count_lock:
            self.active -= 1
        return []


def _run_in_threads(target, n: int = 4) -> None:
    threads = [threading.Thread(target=target) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def test_unwrapped_stand_in_does_overlap():
    # Shows the test can see overlap, so the next test means something.
    inner = OverlapRecorder()
    _run_in_threads(lambda: inner.detect(np.zeros((2, 2, 3), np.uint8)))
    assert inner.most_at_once > 1


def test_serialised_detector_runs_one_call_at_a_time():
    inner = OverlapRecorder()
    shared = SerialisedDetector(inner)
    _run_in_threads(lambda: shared.detect(np.zeros((2, 2, 3), np.uint8)))
    assert inner.most_at_once == 1


def test_app_detector_is_created_once_and_serialised(monkeypatch):
    created = []

    def fake_loader():
        created.append(1)
        time.sleep(0.02)
        return OverlapRecorder()

    monkeypatch.setattr(detector_module, "_detector", None)
    monkeypatch.setattr(detector_module, "_load_mediapipe_detector", fake_loader)
    results = []
    _run_in_threads(lambda: results.append(detector_module.get_people_detector()))
    assert len(created) == 1
    assert all(r is results[0] for r in results)
    assert isinstance(results[0], SerialisedDetector)
