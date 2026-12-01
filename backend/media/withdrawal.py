"""Withdrawal handler (W.1, W.2): delete originals and recording rows for the sessions given.

Registered with Area B's backend.records.withdrawal at app start. Consent is
already marked withdrawn when this runs, so the gate refuses new work meanwhile.
Safe to run more than once.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.media.models import Recording
from backend.media.storage import delete_original


def delete_session_media(db: Session, participant_id: str, session_ids: Iterable[str]) -> int:
    ids = list(session_ids)
    if not ids:
        return 0
    rows = db.scalars(select(Recording).where(Recording.session_id.in_(ids))).all()
    if not rows:
        return 0
    from backend.pose.runner import pose_dir
    from backend.pose.runs import PoseRun

    runs = db.scalars(select(PoseRun).where(PoseRun.recording_id.in_([r.id for r in rows]))).all()
    # Stop queued and running work first; the worker checks for this and discards its output.
    for run in runs:
        if run.state in ("queued", "running"):
            run.state = "cancelled"
    db.commit()
    for run in runs:
        if run.pose_path:
            _delete_file(Path(run.pose_path))
        db.delete(run)
    db.flush()
    for rec in rows:
        delete_original(Path(rec.original_path))
        _delete_tree(pose_dir(get_settings().data_dir, rec.id))
        db.delete(rec)
    db.commit()
    return len(rows)


def _delete_file(path: Path) -> None:
    if path.exists():
        os.chmod(path, 0o600)
        path.unlink()


def _delete_tree(folder: Path) -> None:
    if folder.exists():
        for item in folder.iterdir():
            _delete_file(item)
        folder.rmdir()


def register() -> bool:
    try:
        from backend.records import withdrawal
    except ImportError:
        return False
    withdrawal.register_handler(delete_session_media)
    return True
