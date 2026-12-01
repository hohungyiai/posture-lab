"""Pose-run API (Area A): start processing, progress, pose files.

Contract: docs/contracts/MEDIA_POSE_API.md sections 3 and 3.3.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import current_user
from backend.db import get_db
from backend.media.api import _get_recording, _level, _latest
from backend.media.consent import ConsentGate, get_consent_gate
from backend.media.models import Recording
from backend.pose.jobs import JobQueue, get_job_queue
from backend.pose.runs import PoseRun

router = APIRouter(tags=["pose"])


def run_view(run: PoseRun) -> dict[str, Any]:
    return {
        "pose_run_id": run.id,
        "recording_id": run.recording_id,
        "state": run.state,
        "frames_done": run.frames_done,
        "frames_total": run.frames_total if run.frames_total is not None else "unknown",
        "frames_total_source": run.frames_total_source,
        "stages": run.stages or {
            "pose_2d": {"state": "not_run", "reason": "Not started yet."},
            "pose_3d_estimated": {"state": "not_run", "reason": "Not started yet."},
        },
        "failure_reason": run.failure_reason,
        "provenance": run.provenance or None,
        "pose_file_available": run.state == "complete" and run.pose_path is not None,
        "created_by": run.created_by,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _refuse(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _viewable_run(db: Session, gate: ConsentGate, run_id: str) -> tuple[PoseRun, Recording]:
    run = db.get(PoseRun, run_id)
    if run is None:
        raise _refuse(404, "pose_run_not_found", "This processing run does not exist.")
    rec = _get_recording(db, run.recording_id)
    gate(db, rec.session_id, "record")
    return run, rec


@router.post("/recordings/{recording_id}/process", status_code=202)
def start_processing(
    recording_id: str,
    db: Session = Depends(get_db),
    gate: ConsentGate = Depends(get_consent_gate),
    jobs: JobQueue = Depends(get_job_queue),
    user: str = Depends(current_user),
) -> dict[str, Any]:
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "process")
    intake = _latest(rec.intake_runs)
    if intake is None:
        raise _refuse(409, "intake_needed", "Check the recording for people before processing it.")
    level, reason = _level(rec)
    if level != "basic":
        raise _refuse(409, "not_reviewable", reason or "This recording cannot be processed for review.")
    active = db.scalars(
        select(PoseRun).where(
            PoseRun.recording_id == rec.id, PoseRun.state.in_(("queued", "running"))
        )
    ).first()
    if active is not None:
        raise _refuse(409, "already_processing", "This recording is already being processed.")

    run = PoseRun(recording_id=rec.id, state="queued", created_by=user)
    db.add(run)
    db.commit()
    jobs.submit(run.id)
    db.refresh(run)
    return run_view(run)


@router.get("/recordings/{recording_id}/pose-runs")
def list_runs(
    recording_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> dict[str, Any]:
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "record")
    runs = db.scalars(
        select(PoseRun).where(PoseRun.recording_id == rec.id).order_by(PoseRun.created_at)
    ).all()
    return {"pose_runs": [run_view(r) for r in runs]}


@router.get("/recordings/{recording_id}/progress")
def latest_progress(
    recording_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> dict[str, Any]:
    rec = _get_recording(db, recording_id)
    gate(db, rec.session_id, "record")
    run = db.scalars(
        select(PoseRun).where(PoseRun.recording_id == rec.id).order_by(PoseRun.created_at.desc())
    ).first()
    if run is None:
        raise _refuse(404, "no_pose_run", "This recording has not been processed yet.")
    return run_view(run)


@router.get("/pose-runs/{run_id}")
def get_run(
    run_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> dict[str, Any]:
    run, _ = _viewable_run(db, gate, run_id)
    return run_view(run)


@router.get("/pose-runs/{run_id}/pose")
def get_pose_file(
    run_id: str, db: Session = Depends(get_db), gate: ConsentGate = Depends(get_consent_gate)
) -> FileResponse:
    run, _ = _viewable_run(db, gate, run_id)
    if run.state != "complete" or not run.pose_path or not Path(run.pose_path).exists():
        raise _refuse(
            409,
            "pose_file_not_available",
            run.failure_reason or "This run has not finished, so there is no pose file yet.",
        )
    return FileResponse(run.pose_path, media_type="application/json")
