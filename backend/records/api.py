"""Area B HTTP API, mounted by Area A's app at /api (interface point 1)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import current_user
from backend.db import get_db
from backend.records import audit, consent, copy, levels, retention, sessions, settings, withdrawal
from backend.records.models import Participant, RecordingSession, new_id

router = APIRouter()


class Strict(BaseModel):
    # Unknown fields are refused, so no request can set athlete_confirmed (check 1.7).
    model_config = ConfigDict(extra="forbid")


# ---------- participants and consent (stage 1) ----------


class ParticipantIn(Strict):
    pseudonym: str | None = Field(default=None, max_length=64)

    @field_validator("pseudonym")
    @classmethod
    def strip(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class ConsentIn(Strict):
    adult_attested: Literal["yes", "no", "unsure"]
    record: bool
    process: bool
    retain: bool
    export: bool
    basis_note: str = Field(default="", max_length=2000)


def _consent_out(rec) -> dict:
    return {
        "id": rec.id,
        "version": rec.version,
        "basis": rec.basis,
        "asserted_by": rec.asserted_by,
        "asserted_at": rec.asserted_at,
        "scopes": rec.scopes(),
        "basis_note": rec.basis_note,
        "adult_attested": rec.adult_attested,
        "athlete_confirmed": rec.athlete_confirmed,
        "status": rec.status,
    }


def _participant_out(p: Participant) -> dict:
    latest = consent.latest_consent(p)
    return {
        "id": p.id,
        "pseudonym": p.pseudonym,
        "adult_attested": p.adult_attested,
        "consent_status": consent.status_text(p),
        "consent": _consent_out(latest) if latest else None,
        "permissions": consent.permissions(p),
        "created_by": p.created_by,
        "created_at": p.created_at,
    }


def _get_participant(db: Session, participant_id: str) -> Participant:
    p = db.get(Participant, participant_id)
    if p is None:
        raise HTTPException(404, {"code": "participant_not_found", "message": copy.BLOCK_NO_PARTICIPANT})
    return p


def _auto_pseudonym(db: Session) -> str:
    while True:
        candidate = "P-" + new_id()[:6].upper()
        if db.scalar(select(Participant).where(Participant.pseudonym == candidate)) is None:
            return candidate


@router.post("/participants", status_code=201)
def create_participant(body: ParticipantIn, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = Participant(pseudonym=body.pseudonym or _auto_pseudonym(db), created_by=user)
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, {"code": "pseudonym_taken", "message": copy.PSEUDONYM_TAKEN})
    audit.record(db, actor=user, action="participant_created", entity_type="participant",
                 entity_id=p.id, participant_id=p.id)
    db.commit()
    return _participant_out(p)


@router.get("/participants")
def list_participants(db: Session = Depends(get_db)):
    return [_participant_out(p) for p in db.scalars(select(Participant).order_by(Participant.created_at)).all()]


@router.get("/participants/{participant_id}")
def get_participant(participant_id: str, db: Session = Depends(get_db)):
    return _participant_out(_get_participant(db, participant_id))


@router.get("/participants/{participant_id}/consent/history")
def consent_history(participant_id: str, db: Session = Depends(get_db)):
    p = _get_participant(db, participant_id)
    return [_consent_out(c) for c in p.consents]


@router.get("/consent/form")
def consent_form():
    return {
        "adult_question": copy.ADULT_QUESTION,
        "scopes": [{"key": k, "label": v} for k, v in copy.SCOPE_LABELS.items()],
        "status_wording": copy.CONSENT_STATUS_ACTIVE,
    }


@router.post("/participants/{participant_id}/consent", status_code=201)
def assert_consent(
    participant_id: str, body: ConsentIn, db: Session = Depends(get_db), user: str = Depends(current_user)
):
    p = _get_participant(db, participant_id)
    try:
        saved = consent.assert_consent(
            db,
            p,
            actor=user,
            adult_attested=body.adult_attested,
            scopes={"record": body.record, "process": body.process, "retain": body.retain, "export": body.export},
            basis_note=body.basis_note,
        )
    except consent.AdultNotAttested as exc:
        raise HTTPException(422, {"code": "not_adult", "message": exc.message})
    except consent.ConsentBlocked as exc:
        raise HTTPException(409, {"code": exc.reason, "message": exc.message})
    return {
        "participant": _participant_out(p),
        "withdrawal_code": saved.code,
        "notice": consent.notice_text(p, saved, settings.get(db, "withdrawal_page_url")),
    }


# ---------- sessions (stage 2) ----------


class SessionIn(Strict):
    participant_id: str
    session_date: date | None = None
    date_source: Literal["entered", "file_metadata", "unknown"]
    notes: str = Field(default="", max_length=10000)
    entry_route: str = "existing_footage"
    stated_aim: Literal["basic", "enhanced", "research"] = "basic"


def _session_out(s: RecordingSession) -> dict:
    outcome = levels.cap_level(s.stated_aim, "basic")
    return {
        "id": s.id,
        "participant_id": s.participant_id,
        "session_date": s.session_date.isoformat() if s.session_date else "unknown",
        "date_source": s.date_source,
        "notes": s.notes,
        "entry_route": s.entry_route,
        "stated_aim": s.stated_aim,
        "highest_level_possible": outcome.reached,
        "level_reason": outcome.reason,
        "created_by": s.created_by,
        "created_at": s.created_at,
    }


@router.get("/sessions/options")
def session_options():
    return {
        "entry_routes": [
            {"key": "existing_footage", "available": True},
            {"key": "guided_capture", "available": False, "message": copy.GUIDED_CAPTURE_UNAVAILABLE},
        ],
        "aims": ["basic", "enhanced", "research"],
        "aim_help": copy.AIM_HELP,
        "date_sources": ["entered", "file_metadata", "unknown"],
    }


@router.post("/sessions", status_code=201)
def create_session(body: SessionIn, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = _get_participant(db, body.participant_id)
    blocked = consent.check_scope(p, "record")
    if blocked is not None and blocked.reason == "withdrawn":
        raise HTTPException(409, {"code": blocked.reason, "message": blocked.message})
    try:
        s = sessions.create_session(
            db,
            actor=user,
            participant_id=p.id,
            session_date=body.session_date,
            date_source=body.date_source,
            notes=body.notes,
            entry_route=body.entry_route,
            stated_aim=body.stated_aim,
        )
    except sessions.SessionInvalid as exc:
        raise HTTPException(422, {"code": "invalid_session", "message": exc.message})
    return _session_out(s)


@router.get("/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db)):
    s = db.get(RecordingSession, session_id)
    if s is None:
        raise HTTPException(404, {"code": "session_not_found", "message": copy.SESSION_NOT_FOUND})
    return _session_out(s)


@router.get("/participants/{participant_id}/sessions")
def list_sessions(participant_id: str, db: Session = Depends(get_db)):
    p = _get_participant(db, participant_id)
    return [_session_out(s) for s in p.sessions]


# ---------- withdrawal (W.1, W.2): no sign-in ----------


class WithdrawIn(Strict):
    code: str = Field(min_length=4, max_length=64)


@router.post("/withdraw")
def withdraw(body: WithdrawIn, db: Session = Depends(get_db)):
    result = withdrawal.withdraw_by_code(db, body.code)
    if result is None:
        raise HTTPException(404, {"code": "code_not_recognised", "message": copy.CODE_NOT_RECOGNISED})
    return {
        "deleted": result.completed,
        "message": copy.WITHDRAWAL_DONE if result.completed else copy.WITHDRAWAL_PENDING,
    }


@router.get("/withdrawals/copies-to-delete")
def copies_to_delete(db: Session = Depends(get_db)):
    """Downloaded exports of withdrawn athletes that the coach has not confirmed deleting."""
    return {
        "withdrawals": withdrawal.copies_to_delete(db),
        "message": copy.COPIES_TO_DELETE,
        "confirm_note": copy.COPIES_CONFIRM_NOTE,
    }


@router.post("/withdrawals/{withdrawal_id}/copies-deleted")
def copies_deleted(withdrawal_id: str, db: Session = Depends(get_db), user: str = Depends(current_user)):
    n = withdrawal.confirm_copies_deleted(db, withdrawal_id, user)
    if n == 0:
        raise HTTPException(404, {"code": "nothing_to_confirm", "message": copy.NOTHING_TO_CONFIRM})
    return {"confirmed": n, "confirmed_by": user}


@router.post("/withdrawals/retry-pending")
def retry_pending(db: Session = Depends(get_db)):
    return {"completed": withdrawal.retry_pending(db)}


# ---------- settings and home (W.3) ----------


class SettingIn(Strict):
    value: str | None

    @field_validator("value")
    @classmethod
    def clean(cls, v: str | None) -> str | None:
        return v.strip() if v is not None and v.strip() else None


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {k: settings.get(db, k) for k in sorted(settings.KNOWN)}


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, db: Session = Depends(get_db), user: str = Depends(current_user)):
    if key not in settings.KNOWN:
        raise HTTPException(404, {"code": "unknown_setting", "message": copy.UNKNOWN_SETTING})
    if key == "retention_days" and body.value is not None:
        if not body.value.isdigit() or int(body.value) < 1:
            raise HTTPException(422, {"code": "invalid_setting", "message": copy.RETENTION_DAYS_INVALID})
    settings.put(db, key, body.value, user)
    return {"key": key, "value": settings.get(db, key)}


@router.get("/home")
def home(db: Session = Depends(get_db)):
    return {
        "retention": retention.flags(db),
        "participants": [
            _participant_out(p) for p in db.scalars(select(Participant).order_by(Participant.created_at)).all()
        ],
    }


# Observations and landmark moves (stage 8) live in their own module.
from backend.records.review import router as _review_router  # noqa: E402

router.include_router(_review_router)

from backend.records.comparisons import router as _comparisons_router  # noqa: E402

router.include_router(_comparisons_router)

from backend.records.export import router as _export_router  # noqa: E402

router.include_router(_export_router)
