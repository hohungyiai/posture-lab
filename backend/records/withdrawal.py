"""Athlete withdrawal (W.1, W.2).

Order matters: consent is marked withdrawn and committed first, so the consent
gate blocks every store, process, review and export call while deletion runs.
Then Area A's handlers stop jobs and delete files, then Area B rows go, and a
non-identifying log entry stays.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.records import consent
from backend.records.models import (
    AuditEvent,
    ConsentRecord,
    ExportRecord,
    LandmarkCorrection,
    Observation,
    Participant,
    WithdrawalLog,
    WithdrawnExport,
)
from backend.records.timeutil import utcnow

log = logging.getLogger(__name__)

WITHDRAWAL_ACTOR = "athlete via withdrawal code"

# fn(db, participant_id, session_ids). Must be idempotent: a pending deletion is retried.
Handler = Callable[[Session, str, list[str]], None]
_handlers: list[Handler] = []


def register_handler(fn: Handler) -> Handler:
    if fn not in _handlers:
        _handlers.append(fn)
    return fn


def clear_handlers() -> None:
    """For tests."""
    _handlers.clear()


@dataclass
class WithdrawalResult:
    completed: bool


def _mark_withdrawn(db: Session, participant: Participant) -> None:
    latest = consent.latest_consent(participant)
    if latest is not None and latest.status != "withdrawn":
        # A new version records the withdrawal; earlier versions are not changed.
        participant.consents.append(
            ConsentRecord(
                participant_id=participant.id,
                version=latest.version + 1,
                basis=latest.basis,
                asserted_by=latest.asserted_by,
                asserted_at=latest.asserted_at,
                scope_record=latest.scope_record,
                scope_process=latest.scope_process,
                scope_retain=latest.scope_retain,
                scope_export=latest.scope_export,
                basis_note=latest.basis_note,
                adult_attested=latest.adult_attested,
                athlete_confirmed=False,
                withdrawal_code_id=latest.withdrawal_code_id,
                status="withdrawn",
                created_by=WITHDRAWAL_ACTOR,
            )
        )
    participant.deletion_pending = True
    if participant.withdrawal_log_id is None:
        entry = WithdrawalLog(created_by=WITHDRAWAL_ACTOR)
        db.add(entry)
        db.flush()
        participant.withdrawal_log_id = entry.id
    db.commit()


def _list_downloaded_copies(db: Session, log_id: str, session_ids: list[str]) -> None:
    """Keeps a non-identifying list of downloaded exports so the coach can be asked to delete them."""
    from sqlalchemy import select

    from backend.records.export import export_filename

    rows = db.scalars(
        select(ExportRecord).where(ExportRecord.session_id.in_(session_ids)).order_by(ExportRecord.created_at)
    ).all()
    for r in rows:
        db.add(
            WithdrawnExport(
                withdrawal_log_id=log_id,
                filename=export_filename(r.session_id, r.created_at),
                exported_at=r.created_at,
                exported_by=r.created_by,
                include_originals=r.include_originals,
            )
        )


def copies_to_delete(db: Session) -> list[dict]:
    """Withdrawals with downloaded exports the coach has not yet confirmed deleting."""
    from sqlalchemy import select

    rows = db.scalars(
        select(WithdrawnExport)
        .where(WithdrawnExport.deletion_confirmed_at.is_(None))
        .order_by(WithdrawnExport.exported_at)
    ).all()
    out: dict[str, dict] = {}
    for r in rows:
        entry = db.get(WithdrawalLog, r.withdrawal_log_id)
        group = out.setdefault(
            r.withdrawal_log_id,
            {
                "withdrawal_id": r.withdrawal_log_id,
                "withdrawn_at": entry.withdrawn_at.isoformat() if entry else None,
                "copies": [],
            },
        )
        group["copies"].append(
            {
                "filename": r.filename,
                "exported_at": r.exported_at.isoformat(),
                "exported_by": r.exported_by,
                "include_originals": r.include_originals,
            }
        )
    return list(out.values())


def confirm_copies_deleted(db: Session, log_id: str, user: str) -> int:
    from sqlalchemy import select

    rows = db.scalars(
        select(WithdrawnExport).where(
            WithdrawnExport.withdrawal_log_id == log_id, WithdrawnExport.deletion_confirmed_at.is_(None)
        )
    ).all()
    now = utcnow()
    for r in rows:
        r.deletion_confirmed_by = user
        r.deletion_confirmed_at = now
    db.commit()
    return len(rows)


def _delete(db: Session, participant: Participant) -> WithdrawalResult:
    session_ids = [s.id for s in participant.sessions]
    pid = participant.id
    log_id = participant.withdrawal_log_id
    try:
        for fn in list(_handlers):
            fn(db, pid, session_ids)
    except Exception:  # noqa: BLE001 - any handler failure leaves deletion pending
        log.exception("withdrawal handler did not finish; deletion stays pending")
        db.rollback()
        return WithdrawalResult(completed=False)

    try:
        from backend.records.comparisons import delete_for as _delete_comparisons

        _delete_comparisons(db, pid, session_ids)
        if session_ids and log_id:
            _list_downloaded_copies(db, log_id, session_ids)
        if session_ids:
            db.execute(delete(ExportRecord).where(ExportRecord.session_id.in_(session_ids)))
            db.execute(delete(Observation).where(Observation.session_id.in_(session_ids)))
            db.execute(delete(LandmarkCorrection).where(LandmarkCorrection.session_id.in_(session_ids)))
        db.execute(delete(AuditEvent).where(AuditEvent.participant_id == pid))
        db.delete(participant)
        entry = db.get(WithdrawalLog, log_id) if log_id else None
        if entry is not None:
            entry.outcome = "deleted"
            entry.deletion_completed_at = utcnow()
        db.commit()
        # Parsed pose files may still be held in memory; drop them too.
        from backend.records.pose_source import forget_cached_files

        forget_cached_files()
    except Exception:  # noqa: BLE001 - e.g. rows that still reference these sessions
        log.exception("deleting Area B rows did not finish; deletion stays pending")
        db.rollback()
        return WithdrawalResult(completed=False)
    # The records are deleted by now. Zips left by an interrupted download hold
    # them too; a failure here is logged on its own and does not reopen the deletion.
    try:
        from backend.records.export import sweep_temp_zips

        sweep_temp_zips(pid)
    except Exception:  # noqa: BLE001 - e.g. a permission error on the temp folder
        log.exception("could not remove leftover export zips for a withdrawn athlete; startup will retry")
    return WithdrawalResult(completed=True)


def withdraw_by_code(db: Session, code: str) -> WithdrawalResult | None:
    """Return None if the code is not recognised."""
    participant = consent.find_participant_by_code(db, code)
    if participant is None:
        return None
    _mark_withdrawn(db, participant)
    return _delete(db, participant)


def retry_pending(db: Session) -> int:
    """Retry deletion for every withdrawn participant still pending. Returns how many finished."""
    from sqlalchemy import select

    done = 0
    for participant in db.scalars(select(Participant).where(Participant.deletion_pending)).all():
        if _delete(db, participant).completed:
            done += 1
    return done
