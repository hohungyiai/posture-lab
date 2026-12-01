"""Recording table (Area A).

Rules from spec section 5: unknown is a value, never null-as-default; nothing
derived overwrites anything earlier; every row has created_by and created_at.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


def new_recording_id() -> str:
    return f"rec_{uuid.uuid4().hex}"


def utcnow() -> datetime:
    return datetime.now(UTC)


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_recording_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    original_filename: Mapped[str] = mapped_column(String)
    original_path: Mapped[str] = mapped_column(String)
    original_sha256: Mapped[str] = mapped_column(String(64))
    original_size_bytes: Mapped[int] = mapped_column(Integer)
    media_metadata: Mapped[dict[str, Any]] = mapped_column(JSON)
    relationship: Mapped[str] = mapped_column(String, default="unknown")
    relationship_statement: Mapped[str | None] = mapped_column(String, nullable=True)
    # Intake results and subject choices, oldest first. New runs are appended;
    # earlier entries are never overwritten (spec section 5).
    intake_runs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    subject_choices: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
