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
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import current_user, get_settings
from backend.db import get_db
from backend.media.consent import ConsentGate, get_consent_gate
from backend.media.frames import read_frame
from backend.media.intake import MODEL_SCOPE_NOTE, run_intake, subject_record
from backend.media.jpeg import encode_jpeg
from backend.media.models import Recording, new_recording_id
from backend.media.probe import UNKNOWN, UnreadableVideo, probe
from backend.media.storage import delete_original, store_original
from backend.pose.detector import PeopleDetector, get_people_detector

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


def _latest(items: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    return items[-1] if items else None


def _level(rec: Recording) -> tuple[str, str | None]:
    intake = _latest(rec.intake_runs)
    if intake is None:
        return "not_assessed", None
    if intake["people_detected"] == "several":
        if _latest(rec.subject_choices) is None:
            return "not_assessed", intake["level_reason"]
        return "basic", None
    return intake["level_reached"], intake["level_reason"]


def _review_possible(level: str) -> str:
    return {"basic": "yes", "stored_only": "no"}.get(level, "not_assessed")


def _subject(rec: Recording) -> dict[str, Any] | None:
    chosen = _latest(rec.subject_choices)
    if chosen is not None:
        return chosen
    intake = _latest(rec.intake_runs)
    if intake and intake["people_detected"] == "one":
        return {"selection": "single_person_detected"}
    if intake and intake["people_detected"] == "none":
        return {"selection": "none_detected"}
    return None


def _intake_view(rec: Recording) -> dict[str, Any]:
    intake = _latest(rec.intake_runs)
    if intake is None:
        return {"state": "not_assessed", "people_detected": "not_assessed", "subject": None}
    return {
        "state": intake["state"],
        "people_detected": intake["people_detected"],
        "subject_choice_needed": intake["subject_choice_needed"] and not rec.subject_choices,
        "scope_note": intake["scope_note"],
        "failure_reason": intake["failure_reason"],
        "subject": _subject(rec),
        "checked_at": intake["checked_at"],
        "method": intake["method"],
    }


def _quality_view(rec: Recording) -> dict[str, Any] | None:
    """Quality facts per recording (6.4). Counts, not grades; no overall pass/fail (6.3)."""
    intake = _latest(rec.intake_runs)
    if intake is None:
        return None
    meta = rec.media_metadata
    complete = intake["state"] == "complete"
    return {
        "decodable": "yes" if complete else "no",
        "frames_decoded": intake.get("frames_decoded", UNKNOWN),
        "subject_detected": (
            "not_assessed" if not complete else ("no" if intake["people_detected"] == "none" else "yes")
        ),
        "frames_checked": intake.get("frames_checked", 0) if complete else UNKNOWN,
        "frames_checked_with_a_person": intake.get("frames_with_person", UNKNOWN),
        "frames_checked_with_several_people": intake.get("frames_with_several_people", UNKNOWN),
        "body_regions": "not_assessed",
        "body_regions_note": "Shown after pose processing.",
        "resolution_as_read": {"width_px": meta.get("width_px"), "height_px": meta.get("height_px")},
        "nominal_frame_rate_as_read": meta.get("nominal_frame_rate"),
        "cut_offs": intake["method"],
    }


def recording_view(rec: Recording) -> dict[str, Any]:
    level, reason = _level(rec)
    return {
        "recording_id": rec.id,
        "session_id": rec.session_id,
        "original_filename": rec.original_filename,
        "created_by": rec.created_by,
        "created_at": rec.created_at.isoformat(),
        "upload": {"state": "received", "reason": None},
        "review_possible": _review_possible(level),
        "original": {
            "sha256": rec.original_sha256,
            "size_bytes": rec.original_size_bytes,
            "read_only": True,
        },
        "metadata": rec.media_metadata,
        "relationship": rec.relationship,
        "relationship_statement": rec.relationship_statement,
        "intake": _intake_view(rec),
        "quality": _quality_view(rec),
        "level_reached": level,
        "level_reason": reason,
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
        limit = get_settings().max_upload_bytes
        if upload.size is not None and upload.size > limit:
            results.append(
                _failed(name, f"The file is larger than this installation accepts ({limit} bytes).",
                        code="file_too_large")
            )
            continue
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


@router.post("/recordings/{recording_id}/intake")
def check_recording(
    recording_id: str,
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
    detector: PeopleDetector = Depends(get_people_detector),
) -> dict[str, Any]:
    """Look for people on sampled frames (5.1, 6.4). Adds a new intake run; earlier runs are kept."""
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "process")
    result = run_intake(Path(rec.original_path), detector)
    rec.intake_runs = [*(rec.intake_runs or []), result]
    db.commit()
    return recording_view(rec)


def _frame_or_404(rec: Recording, frame_index: int):
    frame = read_frame(Path(rec.original_path), frame_index) if frame_index >= 0 else None
    if frame is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "frame_not_found", "message": "This recording has no frame with that number."},
        )
    return frame


@router.get("/recordings/{recording_id}/frames/{frame_index}")
def get_frame(
    recording_id: str,
    frame_index: int,
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
) -> Response:
    """One decoded frame as JPEG, for subject picking. Made on request; not stored."""
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "process")
    frame = _frame_or_404(rec, frame_index)
    return Response(
        encode_jpeg(frame.rgb), media_type="image/jpeg", headers={"Cache-Control": "no-store"}
    )


@router.get("/recordings/{recording_id}/people")
def get_people(
    recording_id: str,
    frame_index: int,
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
    detector: PeopleDetector = Depends(get_people_detector),
) -> dict[str, Any]:
    """People found on one frame, as boxes, for the picker (5.2). Not stored."""
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "process")
    frame = _frame_or_404(rec, frame_index)
    boxes = detector.detect(frame.rgb)
    return {
        "frame_index": frame_index,
        "people": [{"person_index": i, "box_px": b.as_dict()} for i, b in enumerate(boxes)],
        "scope_note": MODEL_SCOPE_NOTE if len(boxes) > 1 else None,
        "note": "These boxes are not stored. Only the person you choose is kept.",
    }


class SubjectChoice(BaseModel):
    frame_index: int = Field(ge=0)
    person_index: int = Field(ge=0)


@router.post("/recordings/{recording_id}/subject")
def choose_subject(
    recording_id: str,
    body: SubjectChoice,
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
    detector: PeopleDetector = Depends(get_people_detector),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    """Store the coach's subject choice with who and when (5.2, 5.4). Earlier choices are kept."""
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "process")
    frame = _frame_or_404(rec, body.frame_index)
    boxes = detector.detect(frame.rgb)
    if body.person_index >= len(boxes):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "person_not_found",
                "message": "No person with that number was found on this frame. Pick again.",
            },
        )
    choice = subject_record(body.frame_index, body.person_index, boxes[body.person_index], user)
    rec.subject_choices = [*(rec.subject_choices or []), choice]
    db.commit()
    return recording_view(rec)
