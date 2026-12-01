"""Settings with no hidden defaults (W.3)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.records import audit
from backend.records.models import Setting
from backend.records.timeutil import utcnow

KNOWN = {
    # Days to keep records. Unset until the coach chooses (open question Q6).
    "retention_days",
    # Address printed on the athlete's notice for the withdrawal page.
    "withdrawal_page_url",
}


def get(db: Session, key: str) -> str | None:
    row = db.get(Setting, key)
    return row.value if row else None


def put(db: Session, key: str, value: str | None, actor: str) -> None:
    if key not in KNOWN:
        raise KeyError(key)
    row = db.get(Setting, key)
    old = row.value if row else None
    if row is None:
        db.add(Setting(key=key, value=value, created_by=actor, updated_by=actor))
    else:
        row.value = value
        row.updated_by = actor
        row.updated_at = utcnow()
    audit.record(
        db,
        actor=actor,
        action="setting_changed",
        entity_type="setting",
        entity_id=key,
        participant_id=None,
        detail={"old": old, "new": value},
    )
    db.commit()


def retention_days(db: Session) -> int | None:
    value = get(db, "retention_days")
    return int(value) if value is not None else None
