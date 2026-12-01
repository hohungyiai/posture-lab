"""Comparison (spec stage 10: 10.1 to 10.4).

Two observations of the same athlete, side by side. The server lists what
differs between their sources and records that comparability has not been
established. It never computes a difference between poses (10.3).
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.config import current_user
from backend.db import get_db
from backend.records import audit, copy
from backend.records.models import Comparison, Observation, RecordingSession
from backend.records.pose_source import (
    PoseLookup,
    PoseSourceUnavailable,
    get_pose_lookup,
    get_recording_facts,
    read_pose_file,
)
from backend.records.review import NOTES_LIMIT, _fail, _gate, _obs_out

router = APIRouter(tags=["comparison"])

UNKNOWN = "unknown"


def _same(a: Any, b: Any) -> str:
    if a == UNKNOWN or b == UNKNOWN:
        return "unknown"
    return "same" if a == b else "differs"


def device_comparison(fa: dict[str, Any], fb: dict[str, Any]) -> str:
    """Different known makers (or models) differ. Anything unknown on either side is never "same" (N8)."""
    parts = [(fa["device_make"], fb["device_make"]), (fa["device_model"], fb["device_model"])]
    if any(x != UNKNOWN and y != UNKNOWN and x != y for x, y in parts):
        return "differs"
    if any(UNKNOWN in pair for pair in parts):
        return "unknown"
    return "same"


def _row(aspect: str, a: Any, b: Any) -> dict[str, Any]:
    return {"aspect": aspect, "a": a, "b": b, "comparison": _same(a, b)}


def _video(db: Session, lookup: PoseLookup, pose_run_id: str) -> dict[str, Any]:
    try:
        ref = lookup(db, pose_run_id)
    except PoseSourceUnavailable:
        ref = None
    doc = read_pose_file(ref) if ref is not None else None
    v = (doc or {}).get("video") or {}
    w, h = v.get("width_px"), v.get("height_px")
    rate = v.get("nominal_frame_rate")
    return {
        "resolution": f"{w} × {h}" if isinstance(w, int) and isinstance(h, int) else UNKNOWN,
        "nominal_frame_rate": rate if isinstance(rate, (int, float)) else UNKNOWN,
        "model_version": ((doc or {}).get("provenance") or {}).get("model_version", UNKNOWN),
    }


def _frames(o: Observation) -> str:
    return f"frame {o.frame_start}" if o.frame_start == o.frame_end else f"frames {o.frame_start} to {o.frame_end}"


def differences(
    db: Session,
    a: Observation,
    b: Observation,
    lookup: PoseLookup,
    facts: Callable[[Session, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """What differs between the two observations' sources (10.2). Facts only, no pose values."""
    sa, sb = db.get(RecordingSession, a.session_id), db.get(RecordingSession, b.session_id)
    fa, fb = facts(db, a.recording_id), facts(db, b.recording_id)
    va, vb = _video(db, lookup, a.pose_run_id), _video(db, lookup, b.pose_run_id)

    def date(s: RecordingSession | None) -> str:
        return s.session_date.isoformat() if s is not None and s.session_date is not None else UNKNOWN

    def device(f: dict[str, Any]) -> str:
        if f["device_make"] == UNKNOWN and f["device_model"] == UNKNOWN:
            return UNKNOWN
        if f["device_model"] == UNKNOWN:
            return f"{f['device_make']}, model unknown"
        if f["device_make"] == UNKNOWN:
            return f"maker unknown, {f['device_model']}"
        return f"{f['device_make']} {f['device_model']}"

    return [
        _row("Recording", fa["original_filename"] + f" ({a.recording_id})", fb["original_filename"] + f" ({b.recording_id})"),
        _row("Session", a.session_id, b.session_id),
        _row("Session date", date(sa), date(sb)),
        {"aspect": "Device", "a": device(fa), "b": device(fb), "comparison": device_comparison(fa, fb)},
        _row("Resolution as read", va["resolution"], vb["resolution"]),
        _row("Nominal frame rate as read", va["nominal_frame_rate"], vb["nominal_frame_rate"]),
        _row("Pose model version", va["model_version"], vb["model_version"]),
        _row("Viewpoint", UNKNOWN, UNKNOWN),
        {"aspect": "Frames", "a": _frames(a), "b": _frames(b), "comparison": "not compared"},
    ]


def _pair(db: Session, a_id: str, b_id: str) -> tuple[Observation, Observation, str]:
    if a_id == b_id:
        raise _fail(422, "same_observation", copy.COMPARISON_SAME_OBSERVATION)
    a, b = db.get(Observation, a_id), db.get(Observation, b_id)
    if a is None or b is None:
        raise _fail(404, "observation_not_found", copy.OBSERVATION_NOT_FOUND)
    pa = db.get(RecordingSession, a.session_id).participant_id
    pb = db.get(RecordingSession, b.session_id).participant_id
    if pa != pb:
        raise _fail(422, "different_athletes", copy.COMPARISON_DIFFERENT_ATHLETES)
    return a, b, pa


def _out(c: Comparison, a: Observation, b: Observation) -> dict[str, Any]:
    return {
        "comparison_id": c.id,
        "participant_id": c.participant_id,
        "observation_a": _obs_out(a),
        "observation_b": _obs_out(b),
        "comparability": c.comparability,
        "comparability_statement": copy.COMPARABILITY_NOT_ESTABLISHED,
        "differences": c.differences,
        "limitations": c.limitations,
        "notes": c.notes,
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/comparisons/preview")
def preview(
    a: str,
    b: str,
    db: Session = Depends(get_db),
    lookup: PoseLookup = Depends(get_pose_lookup),
    facts=Depends(get_recording_facts),
) -> dict[str, Any]:
    oa, ob, pid = _pair(db, a, b)
    _gate(db, oa.session_id, "record")
    _gate(db, ob.session_id, "record")
    c = Comparison(
        participant_id=pid,
        observation_a_id=oa.id,
        observation_b_id=ob.id,
        comparability="not_established",
        differences=differences(db, oa, ob, lookup, facts),
        limitations=copy.COMPARISON_LIMITATIONS,
        created_by="",
    )
    out = _out(c, oa, ob)
    out["comparison_id"] = None
    return out


class ComparisonIn(BaseModel):
    observation_a: str
    observation_b: str
    notes: str = ""

    @field_validator("notes")
    @classmethod
    def clean(cls, v: str) -> str:
        v = v.strip()
        if len(v) > NOTES_LIMIT:
            raise ValueError(copy.NOTES_TOO_LONG.format(limit=NOTES_LIMIT))
        return v


@router.post("/comparisons", status_code=201)
def save(
    body: ComparisonIn,
    db: Session = Depends(get_db),
    lookup: PoseLookup = Depends(get_pose_lookup),
    facts=Depends(get_recording_facts),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    oa, ob, pid = _pair(db, body.observation_a, body.observation_b)
    _gate(db, oa.session_id, "process")
    c = Comparison(
        participant_id=pid,
        observation_a_id=oa.id,
        observation_b_id=ob.id,
        comparability="not_established",
        differences=differences(db, oa, ob, lookup, facts),
        limitations=copy.COMPARISON_LIMITATIONS,
        notes=body.notes,
        created_by=user,
    )
    db.add(c)
    db.flush()
    audit.record(
        db,
        actor=user,
        action="comparison_saved",
        entity_type="comparison",
        entity_id=c.id,
        participant_id=pid,
    )
    db.commit()
    return _out(c, oa, ob)


@router.get("/comparisons/{comparison_id}")
def get_one(comparison_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    c = db.get(Comparison, comparison_id)
    if c is None:
        raise _fail(404, "comparison_not_found", copy.COMPARISON_NOT_FOUND)
    a, b = db.get(Observation, c.observation_a_id), db.get(Observation, c.observation_b_id)
    _gate(db, a.session_id, "record")
    return _out(c, a, b)


@router.get("/participants/{participant_id}/comparisons")
def list_for_participant(participant_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(
        select(Comparison).where(Comparison.participant_id == participant_id).order_by(Comparison.created_at)
    ).all()
    out = []
    for c in rows:
        a, b = db.get(Observation, c.observation_a_id), db.get(Observation, c.observation_b_id)
        _gate(db, a.session_id, "record")
        out.append(_out(c, a, b))
    return {"comparisons": out}


@router.get("/observations/{observation_id}")
def get_observation(observation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    o = db.get(Observation, observation_id)
    if o is None:
        raise _fail(404, "observation_not_found", copy.OBSERVATION_NOT_FOUND)
    _gate(db, o.session_id, "record")
    return {**_obs_out(o), "participant_id": db.get(RecordingSession, o.session_id).participant_id}


@router.get("/participants/{participant_id}/observations")
def observations_for_participant(participant_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Every observation of the athlete, across sessions, for choosing what to compare."""
    rows = db.scalars(
        select(Observation)
        .join(RecordingSession, RecordingSession.id == Observation.session_id)
        .where(RecordingSession.participant_id == participant_id)
        .order_by(Observation.created_at)
    ).all()
    if rows:
        _gate(db, rows[0].session_id, "record")
    return {"observations": [_obs_out(o) for o in rows]}


def delete_for(db: Session, participant_id: str, session_ids: list[str]) -> None:
    """Withdrawal: comparisons go before the observations they point at."""
    ids = select(Observation.id).where(Observation.session_id.in_(session_ids))
    db.execute(
        Comparison.__table__.delete().where(
            or_(
                Comparison.participant_id == participant_id,
                Comparison.observation_a_id.in_(ids),
                Comparison.observation_b_id.in_(ids),
            )
        )
    )
