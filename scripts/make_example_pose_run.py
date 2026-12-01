"""Write fixtures/examples/pose_run.example.json, a hand-built example pose file.

Example data, not a result. It is built from a fixed stick figure, not from any
video or model run, so Area B can build screens before real pose files exist.
It covers: a frame where everything is seen; a frame with a hidden arm (inferred)
and a leg the model could not place (unavailable); a frame with no person; and a
frame that failed to decode.

Usage: python scripts/make_example_pose_run.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from backend.pose.landmarks import (
    DEFAULT_RULES,
    LANDMARK_NAMES,
    REGIONS,
    landmark_status,
    region_statuses,
)
from backend.pose.models import POSE_LANDMARKER_FULL

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "fixtures" / "examples" / "pose_run.example.json"

WIDTH, HEIGHT = 1280, 720
TIME_BASE_DEN = 30000  # time_base 1/30000, frames every 1001 ticks (29.97 fps)

# A front-facing standing figure: (x_norm, y_norm) and estimated 3D (x, y, z),
# hip-centred, y down, in model output units (MediaPipe world landmarks).
FIGURE: dict[str, tuple[float, float, float, float, float]] = {
    "nose": (0.500, 0.180, 0.00, -0.62, -0.10),
    "left_eye_inner": (0.506, 0.168, 0.02, -0.65, -0.09),
    "left_eye": (0.511, 0.167, 0.03, -0.65, -0.09),
    "left_eye_outer": (0.516, 0.168, 0.05, -0.65, -0.08),
    "right_eye_inner": (0.494, 0.168, -0.02, -0.65, -0.09),
    "right_eye": (0.489, 0.167, -0.03, -0.65, -0.09),
    "right_eye_outer": (0.484, 0.168, -0.05, -0.65, -0.08),
    "left_ear": (0.524, 0.175, 0.07, -0.63, -0.02),
    "right_ear": (0.476, 0.175, -0.07, -0.63, -0.02),
    "mouth_left": (0.506, 0.195, 0.02, -0.59, -0.09),
    "mouth_right": (0.494, 0.195, -0.02, -0.59, -0.09),
    "left_shoulder": (0.555, 0.270, 0.18, -0.47, 0.00),
    "right_shoulder": (0.445, 0.270, -0.18, -0.47, 0.00),
    "left_elbow": (0.575, 0.400, 0.22, -0.20, 0.02),
    "right_elbow": (0.425, 0.400, -0.22, -0.20, 0.02),
    "left_wrist": (0.580, 0.520, 0.23, 0.05, 0.00),
    "right_wrist": (0.420, 0.520, -0.23, 0.05, 0.00),
    "left_pinky": (0.582, 0.545, 0.24, 0.09, 0.00),
    "right_pinky": (0.418, 0.545, -0.24, 0.09, 0.00),
    "left_index": (0.579, 0.548, 0.23, 0.10, -0.01),
    "right_index": (0.421, 0.548, -0.23, 0.10, -0.01),
    "left_thumb": (0.574, 0.538, 0.22, 0.08, -0.02),
    "right_thumb": (0.426, 0.538, -0.22, 0.08, -0.02),
    "left_hip": (0.535, 0.540, 0.10, 0.00, 0.00),
    "right_hip": (0.465, 0.540, -0.10, 0.00, 0.00),
    "left_knee": (0.538, 0.720, 0.11, 0.42, 0.01),
    "right_knee": (0.462, 0.720, -0.11, 0.42, 0.01),
    "left_ankle": (0.540, 0.890, 0.12, 0.82, 0.04),
    "right_ankle": (0.460, 0.890, -0.12, 0.82, 0.04),
    "left_heel": (0.541, 0.905, 0.12, 0.86, 0.08),
    "right_heel": (0.459, 0.905, -0.12, 0.86, 0.08),
    "left_foot_index": (0.545, 0.925, 0.13, 0.88, -0.08),
    "right_foot_index": (0.455, 0.925, -0.13, 0.88, -0.08),
}


def _scores_for(frame_kind: str, name: str) -> tuple[float, float]:
    """(visibility, presence) as a model might report them."""
    if frame_kind == "occluded":
        if name in {LANDMARK_NAMES[i] for i in REGIONS["left_arm"]}:
            return 0.12, 0.91  # placed but hidden: inferred
        if name in {LANDMARK_NAMES[i] for i in REGIONS["left_leg"]}:
            return 0.03, 0.21  # not placed: unavailable
    return 0.97, 0.99


def _landmarks(frame_kind: str) -> tuple[list[dict], list[dict], dict[str, str]]:
    lm2d, lm3d, statuses = [], [], []
    for i, name in enumerate(LANDMARK_NAMES):
        xn, yn, x3, y3, z3 = FIGURE[name]
        vis, pres = _scores_for(frame_kind, name)
        status = landmark_status(vis, pres, xn, yn)
        statuses.append(status)
        shown = status != "unavailable"
        lm2d.append(
            {
                "index": i,
                "status": status,
                "x_px": round(xn * WIDTH, 2) if shown else None,
                "y_px": round(yn * HEIGHT, 2) if shown else None,
                "raw_model_scores": {"visibility": vis, "presence": pres},
                "model_raw": {"x_norm": xn, "y_norm": yn, "z_norm": round(z3 * 0.5, 4)},
            }
        )
        lm3d.append(
            {
                "index": i,
                "status": status,
                "x": x3 if shown else None,
                "y": y3 if shown else None,
                "z": z3 if shown else None,
                "model_raw": {"x": x3, "y": y3, "z": z3},
            }
        )
    return lm2d, lm3d, region_statuses(statuses)


def _frame(index: int, kind: str) -> dict:
    pts = index * 1001
    base = {"frame_index": index, "pts": pts, "pts_seconds": round(pts / TIME_BASE_DEN, 6)}
    if kind == "undecodable":
        return base | {
            "decoded": False,
            "subject_detected": "not_assessed",
            "people_detected": None,
            "landmarks_2d": None,
            "landmarks_3d_estimated": None,
            "region_status": region_statuses(None),
            "failure_reason": "Frame could not be decoded (example).",
        }
    if kind == "empty":
        return base | {
            "decoded": True,
            "subject_detected": "no",
            "people_detected": 0,
            "landmarks_2d": None,
            "landmarks_3d_estimated": None,
            "region_status": region_statuses(None),
            "failure_reason": None,
        }
    lm2d, lm3d, regions = _landmarks(kind)
    return base | {
        "decoded": True,
        "subject_detected": "yes",
        "people_detected": 1,
        "landmarks_2d": lm2d,
        "landmarks_3d_estimated": lm3d,
        "region_status": regions,
        "failure_reason": None,
    }


def build() -> dict:
    kinds = ["clear", "occluded", "empty", "undecodable"]
    return {
        "schema_version": "0.1.0",
        "is_example": True,
        "example_notice": "Example data, not a result",
        "pose_run_id": "example-pose-run",
        "recording_id": "example-recording",
        "created_at": "2026-12-01T00:00:00Z",
        "created_by": "scripts/make_example_pose_run.py",
        "source": {
            "original_sha256": hashlib.sha256(b"Example data, not a result").hexdigest(),
            "original_filename": "example.mp4",
        },
        "video": {
            "width_px": WIDTH,
            "height_px": HEIGHT,
            "frames_total": len(kinds),
            "time_base": f"1/{TIME_BASE_DEN}",
            "nominal_frame_rate": round(TIME_BASE_DEN / 1001, 4),
        },
        "provenance": {
            "model_name": POSE_LANDMARKER_FULL.model_name,
            "model_version": POSE_LANDMARKER_FULL.model_version,
            "model_file_sha256": POSE_LANDMARKER_FULL.sha256,
            "runtime": {"name": "none (hand-built example)", "version": "n/a"},
            "code_version": "unknown",
            "parameters": {"num_poses": 2, "running_mode": "VIDEO"},
        },
        "status_rules": DEFAULT_RULES.as_dict(),
        "subject": {"selection": "single_person_detected"},
        "coordinate_frames": {
            "landmarks_2d": {
                "units": "px",
                "origin": "top-left corner of the original frame",
                "x_axis": "right",
                "y_axis": "down",
            },
            "landmarks_3d_estimated": {
                "units": "model output units, not established as metric",
                "origin": "model's own origin, approximately the centre of the hips",
                "convention": "MediaPipe world landmarks: x to the image right, y down, z towards the camera is negative",
                "validated": False,
                "note": "Estimated by a single-camera model. Not a measurement.",
            },
        },
        "landmark_names": list(LANDMARK_NAMES),
        "regions": {k: list(v) for k, v in REGIONS.items()},
        "stages": {
            "pose_2d": {"state": "complete", "reason": None},
            "pose_3d_estimated": {"state": "complete", "reason": None},
        },
        "frames": [_frame(i, k) for i, k in enumerate(kinds)],
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build(), indent=2) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
