"""Observations and landmark moves (spec stage 8: 8.1, 8.2, 8.5).

Reads are gated on "record" and writes on "process", like Area A's pose API.
Nothing here edits the pose file: an observation points at frames of an
immutable pose file, and each landmark move is a new version beside the
model's output.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import current_user
from backend.db import get_db
from backend.records import audit, copy
from backend.records.consent import ConsentBlocked, require_scope
from backend.records.models import LandmarkCorrection, Observation
from backend.records.pose_source import (
    PoseLookup,
    PoseRunRef,
    PoseSourceUnavailable,
    get_pose_lookup,
    read_pose_file,
)
from backend.records.sessions import get_participant_id

router = APIRouter(tags=["review"])

NOTES_LIMIT = 4000
STATUSES = ("seen", "inferred", "unavailable")


def _fail(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def _gate(db: Session, session_id: str, scope: str) -> None:
    try:
        require_scope(db, get_participant_id(db, session_id), scope)
    except ConsentBlocked as exc:
        raise _fail(
            403,
            "consent_scope_missing",
            exc.message,
            missing_scope=exc.missing_scope,
            reason=exc.reason,
        ) from exc


def _run(db: Session, lookup: PoseLookup, pose_run_id: str) -> PoseRunRef:
    try:
        ref = lookup(db, pose_run_id)
    except PoseSourceUnavailable as exc:
        raise _fail(503, "pose_runs_unavailable", copy.POSE_RUNS_UNAVAILABLE) from exc
    if ref is None:
        raise _fail(404, "pose_run_not_found", copy.POSE_RUN_NOT_FOUND)
    return ref


def _pose(ref: PoseRunRef) -> dict[str, Any]:
    doc = read_pose_file(ref)
    if doc is None:
        raise _fail(409, "pose_file_not_available", copy.POSE_FILE_NOT_AVAILABLE)
    return doc


def _frame(doc: dict[str, Any], index: int) -> dict[str, Any]:
    frames = doc.get("frames") or []
    for f in frames:
        if f.get("frame_index") == index:
            return f
    first = frames[0].get("frame_index") if frames else "none"
    last = frames[-1].get("frame_index") if frames else "none"
    raise _fail(422, "frame_not_found", copy.FRAME_NOT_FOUND.format(frame=index, first=first, last=last))


def _region_summary(doc: dict[str, Any], start: int, end: int) -> dict[str, Any]:
    """Region status at the start frame, and over a range how many frames had each status."""
    regions = list((doc.get("regions") or {}).keys())
    frames = [f for f in doc.get("frames") or [] if start <= f.get("frame_index", -1) <= end]
    counts = {r: {s: 0 for s in STATUSES} for r in regions}
    for f in frames:
        for r in regions:
            s = (f.get("region_status") or {}).get(r, "unavailable")
            counts[r][s if s in STATUSES else "unavailable"] += 1
    return {
        "at_start": dict(_frame(doc, start).get("region_status") or {}),
        "frames_in_range": len(frames),
        "counts_by_region": counts,
        # Kept apart (N8): "no" was checked and not found; "not_assessed" was never checked.
        "frames_without_athlete": sum(1 for f in frames if f.get("subject_detected") == "no"),
        "frames_not_checked": sum(1 for f in frames if f.get("subject_detected") not in ("yes", "no")),
    }


def _obs_out(o: Observation) -> dict[str, Any]:
    return {
        "observation_id": o.id,
        "session_id": o.session_id,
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
        "created_at": o.created_at.isoformat(),
    }


def _corr_out(c: LandmarkCorrection) -> dict[str, Any]:
    return {
        "correction_id": c.id,
        "pose_run_id": c.pose_run_id,
        "recording_id": c.recording_id,
        "frame_index": c.frame_index,
        "landmark_index": c.landmark_index,
        "version": c.version,
        "x_px": c.x_px,
        "y_px": c.y_px,
        "model": {"x_px": c.model_x_px, "y_px": c.model_y_px, "status": c.model_status},
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat(),
    }


class ObservationIn(BaseModel):
    pose_run_id: str
    frame_start: int = Field(ge=0)
    frame_end: int | None = Field(default=None, ge=0)
    notes: str = ""

    @field_validator("notes")
    @classmethod
    def clean(cls, v: str) -> str:
        v = v.strip()
        if len(v) > NOTES_LIMIT:
            raise ValueError(copy.NOTES_TOO_LONG.format(limit=NOTES_LIMIT))
        return v


@router.post("/observations", status_code=201)
def create_observation(
    body: ObservationIn,
    db: Session = Depends(get_db),
    lookup: PoseLookup = Depends(get_pose_lookup),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    ref = _run(db, lookup, body.pose_run_id)
    _gate(db, ref.session_id, "process")
    doc = _pose(ref)
    end = body.frame_start if body.frame_end is None else body.frame_end
    if end < body.frame_start:
        raise _fail(422, "frame_range_reversed", copy.FRAME_RANGE_REVERSED)
    first = _frame(doc, body.frame_start)
    last = _frame(doc, end)
    obs = Observation(
        session_id=ref.session_id,
        recording_id=ref.recording_id,
        pose_run_id=ref.pose_run_id,
        frame_start=body.frame_start,
        frame_end=end,
        pts_start=first.get("pts"),
        pts_seconds_start=first.get("pts_seconds"),
        pts_end=last.get("pts"),
        pts_seconds_end=last.get("pts_seconds"),
        region_status=_region_summary(doc, body.frame_start, end),
        notes=body.notes,
        created_by=user,
    )
    db.add(obs)
    db.flush()
    audit.record(
        db,
        actor=user,
        action="observation_saved",
        entity_type="observation",
        entity_id=obs.id,
        participant_id=get_participant_id(db, ref.session_id),
    )
    db.commit()
    return _obs_out(obs)


@router.get("/recordings/{recording_id}/observations")
def list_observations(recording_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(
        select(Observation).where(Observation.recording_id == recording_id).order_by(Observation.created_at)
    ).all()
    if rows:
        _gate(db, rows[0].session_id, "record")
    return {"observations": [_obs_out(o) for o in rows]}


def _next_version(db: Session, pose_run_id: str, frame_index: int, landmark_index: int) -> int:
    latest = db.scalar(
        select(func.max(LandmarkCorrection.version)).where(
            LandmarkCorrection.pose_run_id == pose_run_id,
            LandmarkCorrection.frame_index == frame_index,
            LandmarkCorrection.landmark_index == landmark_index,
        )
    )
    return (latest or 0) + 1


class CorrectionIn(BaseModel):
    pose_run_id: str
    frame_index: int = Field(ge=0)
    landmark_index: int = Field(ge=0)
    x_px: float
    y_px: float


@router.post("/corrections", status_code=201)
def create_correction(
    body: CorrectionIn,
    db: Session = Depends(get_db),
    lookup: PoseLookup = Depends(get_pose_lookup),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    ref = _run(db, lookup, body.pose_run_id)
    _gate(db, ref.session_id, "process")
    doc = _pose(ref)
    frame = _frame(doc, body.frame_index)
    names = doc.get("landmark_names") or []
    if body.landmark_index >= len(names):
        raise _fail(422, "landmark_not_found", copy.LANDMARK_NOT_FOUND.format(index=body.landmark_index))
    model = next(
        (lm for lm in frame.get("landmarks_2d") or [] if lm.get("index") == body.landmark_index), None
    )
    if model is None or model.get("status") == "unavailable" or model.get("x_px") is None or model.get("y_px") is None:
        raise _fail(409, "landmark_not_drawn", copy.LANDMARK_NOT_DRAWN)
    video = doc.get("video") or {}
    w, h = video.get("width_px"), video.get("height_px")
    if not (isinstance(w, (int, float)) and isinstance(h, (int, float))) or not (
        0 <= body.x_px <= w and 0 <= body.y_px <= h
    ):
        raise _fail(422, "position_outside_frame", copy.POSITION_OUTSIDE_FRAME)

    version = _next_version(db, ref.pose_run_id, body.frame_index, body.landmark_index)
    corr = LandmarkCorrection(
        session_id=ref.session_id,
        recording_id=ref.recording_id,
        pose_run_id=ref.pose_run_id,
        frame_index=body.frame_index,
        landmark_index=body.landmark_index,
        version=version,
        x_px=body.x_px,
        y_px=body.y_px,
        model_x_px=model["x_px"],
        model_y_px=model["y_px"],
        model_status=model["status"],
        created_by=user,
    )
    db.add(corr)
    try:
        db.flush()
    except IntegrityError as exc:
        # Two saves for the same point at once: the second loses the version number.
        db.rollback()
        raise _fail(409, "move_clashed", copy.MOVE_CLASHED) from exc
    audit.record(
        db,
        actor=user,
        action="landmark_moved",
        entity_type="landmark_correction",
        entity_id=corr.id,
        participant_id=get_participant_id(db, ref.session_id),
        detail={"version": corr.version},
    )
    db.commit()
    return _corr_out(corr)


@router.get("/pose-runs/{pose_run_id}/corrections")
def list_corrections(
    pose_run_id: str,
    db: Session = Depends(get_db),
    lookup: PoseLookup = Depends(get_pose_lookup),
) -> dict[str, Any]:
    ref = _run(db, lookup, pose_run_id)
    _gate(db, ref.session_id, "record")
    rows = db.scalars(
        select(LandmarkCorrection)
        .where(LandmarkCorrection.pose_run_id == pose_run_id)
        .order_by(LandmarkCorrection.frame_index, LandmarkCorrection.landmark_index, LandmarkCorrection.version)
    ).all()
    return {"corrections": [_corr_out(c) for c in rows]}
