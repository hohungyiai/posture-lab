"""Recording API (Area A): upload, original storage, metadata.

Contract: docs/contracts/MEDIA_POSE_API.md section 3.
"""

from __future__ import annotations

import logging
import mimetypes
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import current_user, get_settings
from backend.db import get_db
from backend.media.consent import ConsentGate, get_consent_gate
from backend.media.models import Recording, new_recording_id
from backend.media.probe import UNKNOWN, UnreadableVideo, probe
from backend.media.storage import delete_original, store_original

log = logging.getLogger(__name__)

router = APIRouter(tags=["recordings"])

SEPARATE_REVIEW_NOTE = (
    "Each file is reviewed on its own. Relationships between files are unknown."
)


def _chunks(upload: UploadFile, size: int = 1 << 20) -> Iterator[bytes]:
    upload.file.seek(0)
    while chunk := upload.file.read(size):
        yield chunk


def _display_name(filename: str | None) -> str:
    name = Path(filename or "").name.strip()
    return name or UNKNOWN


def _timing_status(metadata: dict[str, Any]) -> str:
    # Container timestamps exist but nothing has verified them against a reference.
    if metadata.get("timestamp_source") == "container_pts":
        return "provided but unverified"
    return "unavailable"


def recording_view(rec: Recording) -> dict[str, Any]:
    return {
        "recording_id": rec.id,
        "session_id": rec.session_id,
        "original_filename": rec.original_filename,
        "created_by": rec.created_by,
        "created_at": rec.created_at.isoformat(),
        "upload": {"state": "received", "reason": None},
        "review_possible": "not_assessed",
        "original": {
            "sha256": rec.original_sha256,
            "size_bytes": rec.original_size_bytes,
            "read_only": True,
        },
        "metadata": rec.media_metadata,
        "relationship": rec.relationship,
        "relationship_statement": rec.relationship_statement,
        "intake": {"state": "not_assessed", "people_detected": "not_assessed", "subject": None},
        "quality": None,
        "level_reached": "not_assessed",
        "level_reason": None,
        "spatial_status": "not required for this output",
        "timing_status": _timing_status(rec.media_metadata),
        "latest_pose_run_id": None,
    }


def _get_recording(db: Session, recording_id: str) -> Recording:
    rec = db.get(Recording, recording_id)
    if rec is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "recording_not_found", "message": "This recording does not exist."},
        )
    return rec


def _get_viewable_recording(db: Session, gate: ConsentGate, recording_id: str) -> Recording:
    """Every read of a recording goes through the consent gate (W.1).

    After withdrawal, consent is marked withdrawn before deletion runs, so if
    deletion is still pending the recording is refused (403), not shown.
    """
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "record")
    return rec


@router.post("/sessions/{session_id}/recordings")
def upload_recordings(
    session_id: str,
    files: list[UploadFile],
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    gate(db, session_id, "record")
    data_dir = get_settings().data_dir
    results: list[dict[str, Any]] = []

    for upload in files:
        name = _display_name(upload.filename)
        recording_id = new_recording_id()
        try:
            stored = store_original(_chunks(upload), data_dir, recording_id, upload.filename)
        except OSError:
            log.exception("Storing upload %s failed", name)
            results.append(_failed(name, "The file could not be saved. Try uploading it again."))
            continue

        if stored.size_bytes == 0:
            delete_original(stored.path)
            results.append(_failed(name, "The file is empty. Try uploading it again."))
            continue

        try:
            metadata = probe(stored.path)
        except UnreadableVideo as exc:
            delete_original(stored.path)
            results.append(_failed(name, exc.message, code=exc.code))
            continue

        rec = Recording(
            id=recording_id,
            session_id=session_id,
            original_filename=name,
            original_path=str(stored.path),
            original_sha256=stored.sha256,
            original_size_bytes=stored.size_bytes,
            media_metadata=metadata.as_dict(),
            relationship="unknown",
            created_by=user,
        )
        try:
            db.add(rec)
            db.commit()
        except Exception:
            db.rollback()
            delete_original(stored.path)
            log.exception("Saving recording %s failed", recording_id)
            results.append(_failed(name, "The upload could not be recorded. Try uploading it again."))
            continue

        results.append(
            {
                "recording_id": rec.id,
                "original_filename": name,
                "upload": {"state": "received", "reason": None},
                "review_possible": "not_assessed",
                "relationship": "unknown",
            }
        )

    return {"recordings": results, "note": SEPARATE_REVIEW_NOTE}


def _failed(name: str, reason: str, code: str = "upload_failed") -> dict[str, Any]:
    return {
        "recording_id": None,
        "original_filename": name,
        "upload": {"state": "failed", "code": code, "reason": reason, "retry_possible": True},
        "review_possible": "no",
        "relationship": "unknown",
    }


@router.get("/sessions/{session_id}/recordings")
def list_recordings(
    session_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> dict[str, Any]:
    gate(db, session_id, "record")
    rows = db.scalars(
        select(Recording).where(Recording.session_id == session_id).order_by(Recording.created_at)
    ).all()
    return {"recordings": [recording_view(r) for r in rows], "note": SEPARATE_REVIEW_NOTE}


@router.get("/recordings/{recording_id}")
def get_recording(
    recording_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> dict[str, Any]:
    return recording_view(_get_viewable_recording(db, gate, recording_id))


@router.get("/recordings/{recording_id}/original")
def get_original(
    recording_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> FileResponse:
    rec = _get_viewable_recording(db, gate, recording_id)
    path = Path(rec.original_path)
    if not path.exists():
        raise HTTPException(
            status_code=410,
            detail={"code": "original_missing", "message": "The original file is no longer stored."},
        )
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, content_disposition_type="inline",
                        filename=rec.original_filename)
