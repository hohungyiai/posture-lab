"""Run pose estimation over one recording and write its pose output file.

Progress is real: frames_done counts frames actually processed, out of the
number of frames the decoder produced (7.1). A failure stops this run only,
keeps the original, and records a plain reason (7.2). If the estimated 3D part
fails, 2D stays available and the 3D stage says why (7.3). Provenance is
recorded on the run and in the file (7.4). Nothing leaves this machine (7.5).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from backend.config import get_settings
from backend.media.frames import count_frames, iter_frames
from backend.media.models import Recording
from backend.pose.estimator import PoseEstimator, RawPose, num_poses_for
from backend.pose.landmarks import (
    DEFAULT_RULES,
    LANDMARK_NAMES,
    REGIONS,
    landmark_status,
    region_statuses,
)
from backend.pose.runs import PoseRun

log = logging.getLogger(__name__)

SCHEMA_VERSION = "0.1.0"
PROGRESS_EVERY = 5  # frames between progress commits
CANCEL_CHECK_EVERY = 10  # frames between checks for cancellation

EstimatorFactory = Callable[[int], PoseEstimator]

COORDINATE_FRAMES = {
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
}

NO_3D_REASON = "The model returned no estimated 3D landmarks for any frame with the person in it."
NO_SUBJECT_3D_REASON = "No frame had the person in it, so there was nothing to estimate in 3D."
SUBJECT_CHOICE_NEEDED = "More than one person was found. Pick the person to review first."


class RunCancelled(Exception):
    pass


def code_version() -> str:
    env = os.environ.get("POSTURE_LAB_CODE_VERSION", "").strip()
    if env:
        return env
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def pose_dir(data_dir: Path, recording_id: str) -> Path:
    return data_dir / "pose" / recording_id


def _box_centre(pose: RawPose) -> tuple[float, float] | None:
    pts = [
        (lm.x, lm.y)
        for lm in pose.landmarks
        if lm.x is not None and lm.y is not None and (lm.presence or 0) >= DEFAULT_RULES.presence_cutoff
    ]
    if not pts:
        return None
    xs, ys = zip(*pts)
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def pick_subject(
    poses: list[RawPose], reference: tuple[float, float] | None
) -> tuple[RawPose | None, tuple[float, float] | None]:
    """The pose nearest the subject's last known position (normalised coordinates).

    Engineering rule, not validated: with several people, identity across frames
    is kept by nearest box centre to the previous frame's subject.
    """
    scored = [(p, _box_centre(p)) for p in poses]
    scored = [(p, c) for p, c in scored if c is not None]
    if not scored:
        return None, reference
    if reference is None or len(scored) == 1:
        pose, centre = scored[0]
        return pose, centre
    pose, centre = min(
        scored, key=lambda pc: (pc[1][0] - reference[0]) ** 2 + (pc[1][1] - reference[1]) ** 2
    )
    return pose, centre


def _landmarks_2d(pose: RawPose, width: int, height: int) -> tuple[list[dict], list[str]]:
    out, statuses = [], []
    for i, lm in enumerate(pose.landmarks):
        status = landmark_status(lm.visibility, lm.presence, lm.x, lm.y)
        statuses.append(status)
        shown = status != "unavailable"
        out.append(
            {
                "index": i,
                "status": status,
                "x_px": round(lm.x * width, 2) if shown else None,
                "y_px": round(lm.y * height, 2) if shown else None,
                "raw_model_scores": {"visibility": lm.visibility, "presence": lm.presence},
                "model_raw": {"x_norm": lm.x, "y_norm": lm.y, "z_norm": lm.z},
            }
        )
    return out, statuses


def _landmarks_3d(pose: RawPose, statuses: list[str]) -> list[dict] | None:
    if not pose.world:
        return None
    out = []
    for i, w in enumerate(pose.world):
        status = statuses[i]
        shown = status != "unavailable" and None not in (w.x, w.y, w.z)
        out.append(
            {
                "index": i,
                "status": status if shown else "unavailable",
                "x": w.x if shown else None,
                "y": w.y if shown else None,
                "z": w.z if shown else None,
                "model_raw": {"x": w.x, "y": w.y, "z": w.z},
            }
        )
    return out


def _subject_block(rec: Recording) -> dict[str, Any]:
    if rec.subject_choices:
        c = rec.subject_choices[-1]
        return {
            "selection": "coach_selected",
            "frame_index": c["frame_index"],
            "person_index": c["person_index"],
            "confirmed_by": c["confirmed_by"],
            "confirmed_at": c["confirmed_at"],
        }
    return {"selection": "single_person_detected"}


def _write_read_only_json(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".writing-")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(doc, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        os.chmod(path, 0o440)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _check_not_cancelled(db: Session, run_id: str) -> None:
    db.expire_all()
    run = db.get(PoseRun, run_id)
    if run is None or run.state == "cancelled":
        raise RunCancelled()


def process_run(
    sessions: sessionmaker[Session], run_id: str, estimator_factory: EstimatorFactory
) -> None:
    with sessions() as db:
        run = db.get(PoseRun, run_id)
        if run is None or run.state != "queued":
            return
        rec = db.get(Recording, run.recording_id)
        run.state = "running"
        db.commit()
        try:
            _process(db, run, rec, estimator_factory)
        except RunCancelled:
            log.info("Pose run %s cancelled", run_id)
            return
        except Exception as exc:  # one recording failing must not stop others (7.2)
            log.exception("Pose run %s failed", run_id)
            db.rollback()
            run = db.get(PoseRun, run_id)
            if run is None or run.state == "cancelled":
                return
            run.state = "failed"
            run.failure_reason = _plain_reason(exc)
            stages = dict(run.stages or {})
            stages.setdefault("pose_2d", {"state": "failed", "reason": run.failure_reason})
            if stages["pose_2d"]["state"] != "complete":
                stages["pose_2d"] = {"state": "failed", "reason": run.failure_reason}
            stages.setdefault(
                "pose_3d_estimated", {"state": "not_run", "reason": "2D processing did not finish."}
            )
            run.stages = stages
            run.finished_at = datetime.now(UTC)
            db.commit()


def _plain_reason(exc: Exception) -> str:
    import av

    if isinstance(exc, av.FFmpegError):
        return "Part of the video could not be decoded, so processing stopped. The original is kept."
    if isinstance(exc, FileNotFoundError):
        return "A file needed for processing was not found. The original is kept."
    return "Processing stopped because of an unexpected problem. The original is kept; try again."


def _process(db: Session, run: PoseRun, rec: Recording, estimator_factory: EstimatorFactory) -> None:
    original = Path(rec.original_path)
    subject = _subject_block(rec)
    total = count_frames(original)
    run.frames_total = total
    run.frames_total_source = "decoded_count"
    db.commit()

    estimator = estimator_factory(num_poses_for(subject["selection"]))
    try:
        frames, width, height, time_base, stage_3d = _estimate_frames(
            db, run, rec, estimator, subject
        )
    finally:
        estimator.close()

    meta = rec.media_metadata
    provenance = {
        "model_name": estimator.name,
        "model_version": estimator.version,
        "model_file_sha256": estimator.model_file_sha256,
        "runtime": {"name": "mediapipe", "version": getattr(estimator, "runtime_version", "unknown")},
        "code_version": code_version(),
        "parameters": {
            **estimator.parameters,
            "subject_association": "nearest box centre to the previous frame's subject (engineering rule)",
            "status_rules": "see status_rules",
        },
    }
    stages = {"pose_2d": {"state": "complete", "reason": None}, "pose_3d_estimated": stage_3d}
    doc = {
        "schema_version": SCHEMA_VERSION,
        "is_example": False,
        "pose_run_id": run.id,
        "recording_id": rec.id,
        "created_at": run.created_at.isoformat(),
        "created_by": run.created_by,
        "source": {"original_sha256": rec.original_sha256, "original_filename": rec.original_filename},
        "video": {
            "width_px": width or meta.get("width_px"),
            "height_px": height or meta.get("height_px"),
            "frames_total": len(frames),
            "time_base": time_base or meta.get("time_base", "1/1"),
            "nominal_frame_rate": meta.get("nominal_frame_rate", "unknown"),
        },
        "provenance": provenance,
        "status_rules": DEFAULT_RULES.as_dict(),
        "subject": subject,
        "coordinate_frames": COORDINATE_FRAMES,
        "landmark_names": list(LANDMARK_NAMES),
        "regions": {k: list(v) for k, v in REGIONS.items()},
        "stages": stages,
        "frames": frames,
    }

    _check_not_cancelled(db, run.id)
    path = pose_dir(get_settings().data_dir, rec.id) / f"{run.id}.json"
    _write_read_only_json(path, doc)
    try:
        _check_not_cancelled(db, run.id)
    except RunCancelled:
        os.chmod(path, 0o640)
        path.unlink(missing_ok=True)
        raise

    run.pose_path = str(path)
    run.provenance = provenance
    run.stages = stages
    run.frames_done = len(frames)
    run.state = "complete"
    run.finished_at = datetime.now(UTC)
    db.commit()


def _estimate_frames(db, run, rec, estimator, subject):
    frames: list[dict[str, Any]] = []
    reference = None
    width = height = None
    time_base = rec.media_metadata.get("time_base")
    last_ts = -1
    with_subject = with_3d = 0
    failed_3d: str | None = None

    for frame in iter_frames(Path(rec.original_path)):
        if frame.index % CANCEL_CHECK_EVERY == 0:
            _check_not_cancelled(db, run.id)
        height, width = frame.rgb.shape[:2]
        ts = round(frame.pts_seconds * 1000) if frame.pts_seconds is not None else last_ts + 1
        ts = max(ts, last_ts + 1)  # video mode needs strictly increasing timestamps
        last_ts = ts

        poses = estimator.estimate(frame.rgb, ts)
        if subject["selection"] == "coach_selected" and reference is None:
            box = rec.subject_choices[-1]["box_px"]
            reference = ((box["x0"] + box["x1"]) / 2 / width, (box["y0"] + box["y1"]) / 2 / height)
        pose, reference = pick_subject(poses, reference)

        entry: dict[str, Any] = {
            "frame_index": frame.index,
            "pts": frame.pts,
            "pts_seconds": round(frame.pts_seconds, 6) if frame.pts_seconds is not None else None,
            "decoded": True,
            "people_detected": len(poses),
            "failure_reason": None,
        }
        if pose is None:
            entry |= {
                "subject_detected": "no",
                "landmarks_2d": None,
                "landmarks_3d_estimated": None,
                "region_status": region_statuses(None),
            }
        else:
            with_subject += 1
            lm2d, statuses = _landmarks_2d(pose, width, height)
            lm3d = None
            if failed_3d is None:
                try:
                    lm3d = _landmarks_3d(pose, statuses)
                except Exception:  # 3D failing leaves 2D in place (7.3)
                    log.exception("Estimated 3D failed on frame %s", frame.index)
                    failed_3d = (
                        "Estimated 3D could not be produced for this recording "
                        f"(stopped at frame {frame.index}). Video and 2D are available."
                    )
                    for earlier in frames:
                        earlier["landmarks_3d_estimated"] = None
                    lm3d = None
            if lm3d is not None:
                with_3d += 1
            entry |= {
                "subject_detected": "yes",
                "landmarks_2d": lm2d,
                "landmarks_3d_estimated": lm3d,
                "region_status": region_statuses(statuses),
            }
        frames.append(entry)

        run.frames_done = len(frames)
        if len(frames) % PROGRESS_EVERY == 0:
            db.commit()

    if failed_3d:
        stage_3d = {"state": "failed", "reason": failed_3d}
    elif with_subject == 0:
        stage_3d = {"state": "not_run", "reason": NO_SUBJECT_3D_REASON}
    elif with_3d == 0:
        stage_3d = {"state": "failed", "reason": NO_3D_REASON}
    else:
        stage_3d = {"state": "complete", "reason": None}
    return frames, width, height, time_base, stage_3d
