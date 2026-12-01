"""Save and export (spec stage 12: 12.2 to 12.7).

The export is a zip holding `session_record.json`, every complete pose file
byte-for-byte under `pose/`, and the original videos under `originals/` only
when the coach chooses that separately. Every derived value in the record
points at a pose file and frame, and every pose file at its original's
SHA-256, so the record can be traced back (12.7). Nothing is labelled
Research (12.6).
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import current_user
from backend.db import get_db
from backend.records import audit, consent, copy, levels, retention, settings
from backend.records.models import (
    Comparison,
    ExportRecord,
    LandmarkCorrection,
    Observation,
    RecordingSession,
)
from backend.records.review import _fail, _gate
from backend.records.sessions import get_participant_id
from backend.records.timeutil import utcnow

router = APIRouter(tags=["export"])

EXPORT_SCHEMA_VERSION = "posture-lab-session-record/0.1.0"

SessionMedia = Callable[[Session, str], list[dict[str, Any]]]


def area_a_session_media(db: Session, session_id: str) -> list[dict[str, Any]]:
    """Each recording in the session as Area A shows it, with its runs and file paths."""
    try:
        from backend.media.api import recording_view
        from backend.media.models import Recording
        from backend.pose.api import run_view
        from backend.pose.runs import PoseRun
    except ImportError:  # pragma: no cover - only before Area A's code lands
        return []
    out = []
    recs = db.scalars(select(Recording).where(Recording.session_id == session_id).order_by(Recording.created_at)).all()
    for rec in recs:
        runs = db.scalars(select(PoseRun).where(PoseRun.recording_id == rec.id).order_by(PoseRun.created_at)).all()
        out.append(
            {
                "view": recording_view(rec),
                "original_path": rec.original_path,
                "runs": [{"view": run_view(r), "pose_path": r.pose_path} for r in runs],
            }
        )
    return out


def get_session_media() -> SessionMedia:
    return area_a_session_media


def _iso(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    """SHA-256 of a file read in 1 MiB pieces, so a large original is never held in memory."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_name(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in "._-" else "_" for c in name)
    return keep.strip("._") or "original"


TEMP_PREFIX = "posture-lab-export-"


def export_filename(session_id: str, exported_at: datetime) -> str:
    """The download's file name, rebuilt from the export log so a withdrawal can name it."""
    return f"posture-lab-session-{session_id[:8]}-{exported_at.strftime('%Y%m%dT%H%M%SZ')}.zip"


def sweep_temp_zips(participant_id: str | None = None) -> int:
    """Deletes export zips left in the temp folder, e.g. by an interrupted download.

    At startup every one is stale. On withdrawal only the athlete's own are
    removed (their id is in the name); a download already being sent keeps its
    open file handle on Linux and macOS, so it can finish.
    """
    folder = Path(tempfile.gettempdir())
    pattern = f"{TEMP_PREFIX}{participant_id}-*.zip" if participant_id else f"{TEMP_PREFIX}*.zip"
    n = 0
    for f in folder.glob(pattern):
        try:
            f.unlink()
            n += 1
        except FileNotFoundError:
            pass
    return n


class ExportIn(BaseModel):
    include_originals: bool = False


def build(
    db: Session, session_id: str, media: SessionMedia, include_originals: bool, user: str
) -> tuple[Path, dict[str, Any]]:
    """Writes the zip to a temporary file and returns its path and the record inside it.

    Original videos can be several GiB, so they are hashed and copied into the
    zip from disk in pieces; only pose files and the record are held in memory.
    The caller deletes the file once it has been sent.
    """
    s = db.get(RecordingSession, session_id)
    p = s.participant
    latest = consent.latest_consent(p)
    files: dict[str, bytes] = {}
    originals: dict[str, Path] = {}
    pose_index: dict[str, dict[str, Any]] = {}

    recordings = []
    for item in media(db, session_id):
        view = item["view"]
        runs_out = []
        for run in item["runs"]:
            rv = run["view"]
            entry: dict[str, Any] = {
                "pose_run_id": rv["pose_run_id"],
                "state": rv["state"],
                "failure_reason": rv.get("failure_reason"),
                "stages": rv.get("stages"),
                "provenance": rv.get("provenance"),
                "frames_done": rv.get("frames_done"),
                "frames_total": rv.get("frames_total"),
                "created_by": rv.get("created_by"),
                "created_at": rv.get("created_at"),
            }
            path = run.get("pose_path")
            if rv["state"] == "complete" and path and Path(path).exists():
                data = Path(path).read_bytes()
                name = f"pose/{rv['pose_run_id']}.json"
                files[name] = data
                entry["pose_file"] = {"path": name, "sha256": _sha(data)}
                pose_index[rv["pose_run_id"]] = json.loads(data)
            else:
                entry["pose_file"] = None
                entry["pose_file_note"] = copy.EXPORT_NO_POSE_FILE
            runs_out.append(entry)
        rec_out = {**view, "pose_runs": runs_out, "original_included": False}
        if include_originals:
            src = Path(item["original_path"]) if item.get("original_path") else None
            if src is not None and src.is_file():
                name = f"originals/{view['recording_id']}_{_safe_name(view['original_filename'])}"
                originals[name] = src
                rec_out["original_included"] = {"path": name, "sha256": _sha_file(src)}
            else:
                # N8: a chosen original that cannot be found is said, not skipped.
                rec_out["original_note"] = copy.EXPORT_ORIGINAL_MISSING
        recordings.append(rec_out)

    sources = {r["recording_id"]: r["original"]["sha256"] for r in recordings}

    def trace(run_id: str, frames: list[int]) -> dict[str, Any]:
        doc = pose_index.get(run_id)
        return {
            "pose_file": f"pose/{run_id}.json" if doc is not None else None,
            "source_sha256": (doc or {}).get("source", {}).get("original_sha256", "unknown"),
            "frames": frames,
            "provenance": (doc or {}).get("provenance", "unknown"),
        }

    obs_rows = db.scalars(select(Observation).where(Observation.session_id == session_id).order_by(Observation.created_at)).all()
    observations = [
        {
            "observation_id": o.id,
            "recording_id": o.recording_id,
            "pose_run_id": o.pose_run_id,
            "frame_start": o.frame_start,
            "frame_end": o.frame_end,
            "pts_start": o.pts_start,
            "pts_seconds_start": o.pts_seconds_start,
            "pts_end": o.pts_end,
            "pts_seconds_end": o.pts_seconds_end,
            "region_status": o.region_status,
            "notes": o.notes,
            "created_by": o.created_by,
            "created_at": _iso(o.created_at),
            "traces_to": trace(o.pose_run_id, [o.frame_start, o.frame_end]),
        }
        for o in obs_rows
    ]

    corr_rows = db.scalars(
        select(LandmarkCorrection)
        .where(LandmarkCorrection.session_id == session_id)
        .order_by(LandmarkCorrection.pose_run_id, LandmarkCorrection.frame_index, LandmarkCorrection.landmark_index, LandmarkCorrection.version)
    ).all()
    corrections = {
        "note": copy.EXPORT_CORRECTIONS_NOTE,
        "units": "px, pixels of the original frame, origin top-left, x right, y down",
        "moves": [
            {
                "correction_id": c.id,
                "recording_id": c.recording_id,
                "pose_run_id": c.pose_run_id,
                "frame_index": c.frame_index,
                "landmark_index": c.landmark_index,
                "version": c.version,
                "coach_position": {"x_px": c.x_px, "y_px": c.y_px},
                "model_output": {"x_px": c.model_x_px, "y_px": c.model_y_px, "status": c.model_status},
                "created_by": c.created_by,
                "created_at": _iso(c.created_at),
                "traces_to": trace(c.pose_run_id, [c.frame_index]),
            }
            for c in corr_rows
        ],
    }

    obs_ids = [o.id for o in obs_rows]
    comp_rows = (
        db.scalars(
            select(Comparison).where(Comparison.observation_a_id.in_(obs_ids) | Comparison.observation_b_id.in_(obs_ids))
        ).all()
        if obs_ids
        else []
    )
    comparisons = [
        {
            "comparison_id": c.id,
            "observation_a": c.observation_a_id,
            "observation_b": c.observation_b_id,
            "outside_this_export": {
                side: {"observation_id": oid, "note": copy.EXPORT_OTHER_SESSION}
                for side, oid in (("observation_a", c.observation_a_id), ("observation_b", c.observation_b_id))
                if oid not in obs_ids
            },
            "comparability": c.comparability,
            "differences": c.differences,
            "limitations": c.limitations,
            "notes": c.notes,
            "created_by": c.created_by,
            "created_at": _iso(c.created_at),
        }
        for c in comp_rows
    ]

    flags = [f for f in retention.flags(db)["flags"] if f.get("participant_id") == p.id]
    outcome = levels.cap_level(s.stated_aim, "basic")
    record = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "header": {
            "record_type": "basic_descriptive_record",
            "statement": copy.EXPORT_HEADER,
            "level": "basic",
            "exported_at": utcnow().isoformat(),
            "exported_by": user,
            "originals_included": include_originals,
            "originals_note": copy.EXPORT_ORIGINALS_NOTE,
            "contains_example_data": any(d.get("is_example") is True for d in pose_index.values()),
            "example_notice": (
                copy.EXPORT_EXAMPLE_NOTICE if any(d.get("is_example") is True for d in pose_index.values()) else None
            ),
            "on_withdrawal": copy.EXPORT_ON_WITHDRAWAL,
            "originals_missing": [
                r["recording_id"] for r in recordings if include_originals and not r["original_included"]
            ],
        },
        "participant": {"participant_id": p.id, "pseudonym": p.pseudonym},
        "consent": {
            "basis": latest.basis if latest else "none",
            "athlete_confirmed": False,
            "note": copy.EXPORT_CONSENT_NOTE,
            "status": latest.status if latest else "none",
            "scopes": latest.scopes() if latest else {},
            "asserted_by": latest.asserted_by if latest else None,
            "asserted_at": _iso(latest.asserted_at) if latest else None,
            "basis_note": latest.basis_note if latest else "",
            "version": latest.version if latest else None,
        },
        "retention": {
            "retention_days": settings.retention_days(db) if settings.retention_days(db) is not None else "not set",
            "retain_scope": bool(latest and latest.scope_retain),
            "flags": flags,
        },
        "session": {
            "session_id": s.id,
            "session_date": s.session_date.isoformat() if s.session_date else "unknown",
            "date_source": s.date_source,
            "notes": s.notes,
            "entry_route": s.entry_route,
            "stated_aim": s.stated_aim,
            "level_possible": outcome.reached,
            "level_reason": outcome.reason,
            "created_by": s.created_by,
            "created_at": _iso(s.created_at),
        },
        "units": {
            "landmarks_2d": "px, pixels of the original frame, origin top-left, x right, y down (see each pose file's coordinate_frames)",
            "landmarks_3d_estimated": {
                "note": copy.EXPORT_3D_NOTE,
                "validated": False,
                "see": "coordinate_frames in each pose file",
            },
            "time": "pts in the recording's time_base; pts_seconds in seconds",
        },
        "missing_values": copy.EXPORT_MISSING_VALUES,
        "recordings": recordings,
        "observations": observations,
        "landmark_corrections": corrections,
        "comparisons": comparisons,
        "source_hashes": sources,
    }
    data = json.dumps(record, indent=2, sort_keys=False, default=_iso).encode()
    fd, tmp = tempfile.mkstemp(prefix=f"{TEMP_PREFIX}{p.id}-", suffix=".zip")
    os.close(fd)
    out = Path(tmp)
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            z.writestr("session_record.json", data)
            for name, content in files.items():
                z.writestr(name, content)
            for name, src in originals.items():
                # Videos are already compressed; stored as they are, copied from disk in pieces.
                z.write(src, name, compress_type=zipfile.ZIP_STORED)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    record["_record_sha256"] = _sha(data)
    record["_files"] = ["session_record.json", *files.keys(), *originals.keys()]
    return out, record


@router.post("/sessions/{session_id}/export")
def export_session(
    session_id: str,
    body: ExportIn,
    db: Session = Depends(get_db),
    media: SessionMedia = Depends(get_session_media),
    user: str = Depends(current_user),
) -> FileResponse:
    if db.get(RecordingSession, session_id) is None:
        raise _fail(404, "session_not_found", copy.SESSION_NOT_FOUND)
    # 12.2 and 12.5: the export, with or without originals, needs "export".
    _gate(db, session_id, "export")
    path, record = build(db, session_id, media, body.include_originals, user)
    row = ExportRecord(
        session_id=session_id,
        include_originals=body.include_originals,
        record_sha256=record["_record_sha256"],
        files=record["_files"],
        created_by=user,
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        actor=user,
        action="session_exported",
        entity_type="export",
        entity_id=row.id,
        participant_id=get_participant_id(db, session_id),
        detail={"include_originals": body.include_originals},
    )
    try:
        db.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    # Streamed from the temporary file, which is deleted once it has been sent.
    return FileResponse(
        path,
        media_type="application/zip",
        filename=export_filename(session_id, row.created_at),
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/sessions/{session_id}/exports")
def list_exports(session_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    _gate(db, session_id, "record")
    rows = db.scalars(select(ExportRecord).where(ExportRecord.session_id == session_id).order_by(ExportRecord.created_at)).all()
    return {
        "exports": [
            {
                "export_id": r.id,
                "filename": export_filename(r.session_id, r.created_at),
                "include_originals": r.include_originals,
                "record_sha256": r.record_sha256,
                "files": r.files,
                "created_by": r.created_by,
                "created_at": _iso(r.created_at),
            }
            for r in rows
        ]
    }
