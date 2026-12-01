"""Withdrawal handler (W.1, W.2): delete originals and recording rows for the sessions given.

Registered with Area B's backend.records.withdrawal at app start. Consent is
already marked withdrawn when this runs, so the gate refuses new work meanwhile.
Safe to run more than once.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.media.models import Recording
from backend.media.storage import delete_original


def delete_session_media(db: Session, participant_id: str, session_ids: Iterable[str]) -> int:
    ids = list(session_ids)
    if not ids:
        return 0
    rows = db.scalars(select(Recording).where(Recording.session_id.in_(ids))).all()
    for rec in rows:
        delete_original(Path(rec.original_path))
        db.delete(rec)
    db.commit()
    return len(rows)


def register() -> bool:
    try:
        from backend.records import withdrawal
    except ModuleNotFoundError:
        return False
    withdrawal.register_handler(delete_session_media)
    return True
