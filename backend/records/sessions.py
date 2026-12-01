"""Sessions (spec stage 2)."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from backend.records import audit, copy
from backend.records.models import RecordingSession


class SessionNotFound(LookupError):
    pass


class SessionInvalid(ValueError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def get_participant_id(db: Session, session_id: str) -> str:
    """Interface point 3: Area A resolves a session to its participant for the consent gate."""
    row = db.get(RecordingSession, session_id)
    if row is None:
        raise SessionNotFound(session_id)
    return row.participant_id


def validate(date_source: str, session_date: date | None, entry_route: str) -> None:
    if entry_route != "existing_footage":
        raise SessionInvalid(copy.GUIDED_CAPTURE_UNAVAILABLE)
    if date_source == "unknown" and session_date is not None:
        raise SessionInvalid(copy.SESSION_DATE_NOT_ALLOWED)
    if date_source in ("entered", "file_metadata") and session_date is None:
        raise SessionInvalid(copy.SESSION_DATE_REQUIRED.format(source=date_source))


def create_session(
    db: Session,
    *,
    actor: str,
    participant_id: str,
    session_date: date | None,
    date_source: str,
    notes: str,
    entry_route: str,
    stated_aim: str,
) -> RecordingSession:
    validate(date_source, session_date, entry_route)
    row = RecordingSession(
        participant_id=participant_id,
        session_date=session_date,
        date_source=date_source,
        notes=notes,
        entry_route=entry_route,
        stated_aim=stated_aim,
        created_by=actor,
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="session_created",
        entity_type="session",
        entity_id=row.id,
        participant_id=participant_id,
        detail={"date_source": date_source, "stated_aim": stated_aim},
    )
    db.commit()
    return row
