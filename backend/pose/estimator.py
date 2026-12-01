"""Per-frame pose estimates from MediaPipe Pose Landmarker (video mode).

Returns raw model output only: normalised 2D landmarks with visibility and
presence scores, and the model's world landmarks (estimated 3D, model units).
Turning these into seen / inferred / unavailable happens in runner.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from backend.pose.detector import MAX_PEOPLE


@dataclass(frozen=True)
class RawLandmark:
    x: float | None
    y: float | None
    z: float | None
    visibility: float | None
    presence: float | None


@dataclass(frozen=True)
class RawWorldLandmark:
    x: float | None
    y: float | None
    z: float | None


@dataclass(frozen=True)
class RawPose:
    landmarks: list[RawLandmark]  # normalised image coordinates
    world: list[RawWorldLandmark] | None  # None when the model gave no world landmarks


class PoseEstimator(Protocol):
    name: str
    version: str
    model_file_sha256: str
    parameters: dict[str, object]

    def estimate(self, rgb: np.ndarray, timestamp_ms: int) -> list[RawPose]: ...

    def close(self) -> None: ...


class MediaPipePoseEstimator:
    """One instance per pose run: video mode keeps tracking state between frames."""

    def __init__(self, model_path: Path, model_sha256: str, model_version: str, num_poses: int):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        self.name = "MediaPipe Pose Landmarker (full)"
        self.version = model_version
        self.model_file_sha256 = model_sha256
        self.runtime_version = mp.__version__
        self.parameters = {
            "running_mode": "VIDEO",
            "num_poses": num_poses,
            "min_pose_detection_confidence": 0.5,
            "min_pose_presence_confidence": 0.5,
            "min_tracking_confidence": 0.5,
            "output_segmentation_masks": False,
        }
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=num_poses,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_segmentation_masks=False,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)

    def estimate(self, rgb: np.ndarray, timestamp_ms: int) -> list[RawPose]:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        poses = []
        for i, pose in enumerate(result.pose_landmarks):
            world = result.pose_world_landmarks[i] if i < len(result.pose_world_landmarks) else None
            poses.append(
                RawPose(
                    landmarks=[RawLandmark(lm.x, lm.y, lm.z, lm.visibility, lm.presence) for lm in pose],
                    world=[RawWorldLandmark(w.x, w.y, w.z) for w in world] if world else None,
                )
            )
        return poses

    def close(self) -> None:
        self._landmarker.close()


def mediapipe_estimator(num_poses: int) -> MediaPipePoseEstimator:
    from backend.config import get_settings
    from backend.pose.models import POSE_LANDMARKER_FULL, verify_model

    path = verify_model(POSE_LANDMARKER_FULL, get_settings().models_dir)
    return MediaPipePoseEstimator(
        path, POSE_LANDMARKER_FULL.sha256, POSE_LANDMARKER_FULL.model_version, num_poses
    )


def num_poses_for(selection: str) -> int:
    """One pose when one person was found; several when the coach picked among people."""
    return MAX_PEOPLE if selection == "coach_selected" else 1
