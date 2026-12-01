"""Consent gate used by Area A routes. The rules live in Area B (backend.records).

Area A never decides consent itself. Until Area B's package is installed, the gate
fails closed: every gated action is refused.
"""

from __future__ import annotations

from typing import Protocol

from fastapi import HTTPException
from sqlalchemy.orm import Session


class ConsentGate(Protocol):
    def __call__(self, db: Session, session_id: str, scope: str) -> None: ...


def records_gate(db: Session, session_id: str, scope: str) -> None:
    """Check ``scope`` for the participant behind ``session_id``; raise 403/404 if blocked."""
    try:
        from backend.records import consent, sessions
    except ModuleNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "consent_records_unavailable",
                "message": "Consent records are not available, so nothing can be stored or processed.",
            },
        ) from exc

    try:
        participant_id = sessions.get_participant_id(db, session_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "session_not_found", "message": "This session does not exist."},
        ) from exc

    try:
        consent.require_scope(db, participant_id, scope)
    except consent.ConsentBlocked as blocked:
        raise HTTPException(status_code=403, detail=consent_blocked_detail(blocked)) from blocked


def consent_blocked_detail(blocked: object) -> dict[str, object]:
    return {
        "code": "consent_scope_missing",
        "message": getattr(blocked, "message", str(blocked)),
        "missing_scope": getattr(blocked, "missing_scope", None),
        "reason": getattr(blocked, "reason", None),
    }


def get_consent_gate() -> ConsentGate:
    """FastAPI dependency. Tests override it with a stub."""
    return records_gate
