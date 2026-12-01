"""PoseRun table: one row per processing of a recording by one model version (spec section 5).

Re-processing adds a row; nothing earlier is overwritten (12.1).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base
from backend.media.models import utcnow


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex}"


class PoseRun(Base):
    __tablename__ = "pose_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_run_id)
    recording_id: Mapped[str] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), index=True
    )
    state: Mapped[str] = mapped_column(String, default="queued")
    frames_done: Mapped[int] = mapped_column(Integer, default=0)
    # Integer, or None while unknown. Shown as "unknown", never as 0.
    frames_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frames_total_source: Mapped[str] = mapped_column(String, default="unknown")
    stages: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    failure_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    pose_path: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
