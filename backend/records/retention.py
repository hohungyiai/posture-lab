"""Retention flags for the home screen (W.3)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.records import consent, copy, settings
from backend.records.models import Participant, RecordingSession
from backend.records.timeutil import utcnow


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def flags(db: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    days = settings.retention_days(db)
    items: list[dict] = []

    pending = db.scalars(select(Participant).where(Participant.deletion_pending)).all()
    for p in pending:
        # Show the internal id only: the coach needs to know a deletion is outstanding.
        items.append({"kind": "deletion_pending", "participant_id": p.id, "message": copy.DELETION_PENDING_FLAG})

    if days is not None:
        cutoff = now - timedelta(days=days)
        for s in db.scalars(select(RecordingSession)).all():
            if _aware(s.created_at) < cutoff:
                items.append(
                    {
                        "kind": "past_retention",
                        "participant_id": s.participant_id,
                        "session_id": s.id,
                        "message": copy.RETENTION_PAST.format(days=days),
                    }
                )

    for p in db.scalars(select(Participant).where(Participant.deletion_pending.is_(False))).all():
        latest = consent.latest_consent(p)
        if latest is not None and latest.status == "active" and not latest.scope_retain and p.sessions:
            items.append(
                {"kind": "retain_not_covered", "participant_id": p.id, "message": copy.RETENTION_NO_RETAIN_SCOPE}
            )

    return {
        "retention_days": days,
        "retention_message": copy.RETENTION_NOT_SET if days is None else None,
        "flags": items,
    }
