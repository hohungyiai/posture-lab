"""The real MediaPipe detector, on frames made for the test (no people in them).

Needs the model file: run `python -m scripts.fetch_models` first (CI does).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from backend.pose.models import POSE_LANDMARKER_FULL, verify_model

MODELS_DIR = Path(os.environ.get("POSTURE_LAB_MODELS_DIR", "models")).resolve()


@pytest.fixture(scope="module")
def detector():
    try:
        path = verify_model(POSE_LANDMARKER_FULL, MODELS_DIR)
    except FileNotFoundError:
        if os.environ.get("CI"):
            raise
        pytest.skip("Model not fetched; run python -m scripts.fetch_models")
    from backend.pose.detector import MediaPipePeopleDetector

    d = MediaPipePeopleDetector(path)
    yield d
    d.close()


@pytest.mark.parametrize("fill", [0, 128, 255])
def test_plain_frames_have_no_people(detector, fill):
    assert detector.detect(np.full((240, 320, 3), fill, dtype=np.uint8)) == []


def test_test_pattern_has_no_people(detector):
    img = np.zeros((240, 320, 3), dtype=np.uint8)
    for i in range(8):
        img[:, i * 40 : (i + 1) * 40] = ((i * 37) % 255, (i * 91) % 255, (i * 53) % 255)
    assert detector.detect(img) == []


def test_video_mode_estimator_returns_nothing_for_frames_without_people(detector):
    from backend.pose.estimator import MediaPipePoseEstimator

    est = MediaPipePoseEstimator(
        verify_model(POSE_LANDMARKER_FULL, MODELS_DIR),
        POSE_LANDMARKER_FULL.sha256,
        POSE_LANDMARKER_FULL.model_version,
        num_poses=1,
    )
    try:
        for ts in (0, 40, 80):
            assert est.estimate(np.full((240, 320, 3), 90, dtype=np.uint8), ts) == []
        assert est.parameters["running_mode"] == "VIDEO"
    finally:
        est.close()
