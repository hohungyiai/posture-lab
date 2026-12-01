"""Read Area A's pose runs and pose files for observations and corrections.

Area A owns the tables and files (docs/contracts/MEDIA_POSE_API.md 3.3). This
module only reads them. The lookup is a FastAPI dependency so tests can supply
a pose file without running Area A's processing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class PoseRunRef:
    pose_run_id: str
    recording_id: str
    session_id: str
    state: str
    pose_path: str | None


class PoseSourceUnavailable(Exception):
    """Area A's pose runs are not part of this build."""


PoseLookup = Callable[[Session, str], "PoseRunRef | None"]


def area_a_lookup(db: Session, pose_run_id: str) -> PoseRunRef | None:
    try:
        from backend.media.models import Recording
        from backend.pose.runs import PoseRun
    except ImportError as exc:  # pragma: no cover - only before Area A's pose runs land
        raise PoseSourceUnavailable from exc
    run = db.get(PoseRun, pose_run_id)
    if run is None:
        return None
    rec = db.get(Recording, run.recording_id)
    if rec is None:
        return None
    return PoseRunRef(run.id, rec.id, rec.session_id, run.state, run.pose_path)


def get_pose_lookup() -> PoseLookup:
    return area_a_lookup


# Pose files for long recordings can be large, so only the last few are kept parsed.
@lru_cache(maxsize=2)
def _read(path: str, mtime_ns: int) -> dict[str, Any]:
    return json.loads(Path(path).read_text())


def read_pose_file(ref: PoseRunRef) -> dict[str, Any] | None:
    """The pose file, or None if the run has none. Pose files are written once and read-only."""
    if ref.state != "complete" or not ref.pose_path:
        return None
    p = Path(ref.pose_path)
    if not p.exists():
        return None
    return _read(str(p), p.stat().st_mtime_ns)


def forget_cached_files() -> None:
    """Drop every parsed pose file held in memory. Called on withdrawal."""
    _read.cache_clear()


def recording_facts(db: Session, recording_id: str) -> dict[str, Any]:
    """File name and device as Area A read them. Missing values are "unknown"."""
    try:
        from backend.media.models import Recording
    except ImportError:  # pragma: no cover
        return {"original_filename": "unknown", "device_make": "unknown", "device_model": "unknown"}
    rec = db.get(Recording, recording_id)
    meta = (rec.media_metadata or {}) if rec is not None else {}

    def val(key: str) -> Any:
        v = meta.get(key)
        return "unknown" if v in (None, "") else v

    return {
        "original_filename": rec.original_filename if rec is not None else "unknown",
        "device_make": val("device_make"),
        "device_model": val("device_model"),
    }


def get_recording_facts() -> Callable[[Session, str], dict[str, Any]]:
    return recording_facts
