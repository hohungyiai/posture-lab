"""Finding people on a frame, for intake (5.1) and subject picking (5.2).

Only boxes and counts leave this module. Landmarks of people other than the
chosen subject are never stored.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from backend.pose.landmarks import DEFAULT_RULES


@dataclass(frozen=True)
class PersonBox:
    """Box around one detected person, in pixels of the original frame."""

    x0: float
    y0: float
    x1: float
    y1: float

    def as_dict(self) -> dict[str, float]:
        return {k: round(v, 1) for k, v in self.__dict__.items()}

    @property
    def centre(self) -> tuple[float, float]:
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)


class PeopleDetector(Protocol):
    name: str

    def detect(self, rgb: np.ndarray) -> list[PersonBox]: ...


# How many people the detector looks for on one frame. Engineering default, not a
# validated limit: more people than this are counted as this many.
MAX_PEOPLE = 4


class MediaPipePeopleDetector:
    """Uses MediaPipe Pose Landmarker in single-image mode to find people.

    The model card lists images with several people as outside the model's
    intended use; callers say so wherever more than one person is found.
    """

    name = "mediapipe_pose_landmarker"

    def __init__(self, model_path: Path, max_people: int = MAX_PEOPLE):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=max_people,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)

    def detect(self, rgb: np.ndarray) -> list[PersonBox]:
        height, width = rgb.shape[:2]
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect(image)
        boxes = []
        for pose in result.pose_landmarks:
            pts = [
                (lm.x, lm.y)
                for lm in pose
                if (lm.presence or 0) >= DEFAULT_RULES.presence_cutoff
            ]
            if not pts:
                continue
            xs = [min(max(x, 0.0), 1.0) * width for x, _ in pts]
            ys = [min(max(y, 0.0), 1.0) * height for _, y in pts]
            boxes.append(PersonBox(min(xs), min(ys), max(xs), max(ys)))
        boxes.sort(key=lambda b: (b.x0, b.y0))
        return boxes

    def close(self) -> None:
        self._landmarker.close()



class SerialisedDetector:
    """Lets only one thread at a time call the wrapped detector.

    FastAPI runs sync endpoints in a thread pool, and one MediaPipe landmarker is
    shared by the whole process. MediaPipe does not document concurrent calls as
    safe, and the subject choice stores the box at a chosen index, so calls are
    serialised.
    """

    def __init__(self, inner: PeopleDetector):
        self._inner = inner
        self._lock = threading.Lock()
        self.name = inner.name

    def detect(self, rgb: np.ndarray) -> list[PersonBox]:
        with self._lock:
            return self._inner.detect(rgb)


_detector: SerialisedDetector | None = None
_detector_lock = threading.Lock()


def _load_mediapipe_detector() -> PeopleDetector:
    from backend.config import get_settings
    from backend.pose.models import POSE_LANDMARKER_FULL, verify_model

    return MediaPipePeopleDetector(verify_model(POSE_LANDMARKER_FULL, get_settings().models_dir))


def get_people_detector() -> PeopleDetector:
    """FastAPI dependency. Loads the hash-checked model once, behind a lock. Tests override it."""
    global _detector
    with _detector_lock:
        if _detector is None:
            _detector = SerialisedDetector(_load_mediapipe_detector())
        return _detector
