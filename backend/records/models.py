"""Area B tables (spec section 5).

Rules: unknown is stored as a value, nothing derived overwrites earlier rows,
every row has created_by and created_at.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    JSON,
    Float,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base
from backend.records.timeutil import utcnow

SCOPES = ("record", "process", "retain", "export")
ADULT_ANSWERS = ("yes", "no", "unsure")
DATE_SOURCES = ("entered", "file_metadata", "unknown")
ENTRY_ROUTES = ("existing_footage",)
AIMS = ("basic", "enhanced", "research")


def new_id() -> str:
    return uuid.uuid4().hex


class Participant(Base):
    __tablename__ = "participants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    pseudonym: Mapped[str] = mapped_column(String(64), unique=True)
    # "not_asked" until the coach answers the 18-or-over question.
    adult_attested: Mapped[str] = mapped_column(String(16), default="not_asked")
    deletion_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    withdrawal_log_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    consents: Mapped[list[ConsentRecord]] = relationship(
        back_populates="participant", order_by="ConsentRecord.version", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[RecordingSession]] = relationship(
        back_populates="participant", cascade="all, delete-orphan"
    )
    withdrawal_codes: Mapped[list[WithdrawalCode]] = relationship(cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(
            "adult_attested IN ('not_asked','yes','no','unsure')", name="ck_participant_adult"
        ),
    )


class WithdrawalCode(Base):
    """Every code ever issued for a participant stays valid until withdrawal.

    Only a hash is stored; the code itself is shown once, on the printable notice.
    """

    __tablename__ = "withdrawal_codes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    participant_id: Mapped[str] = mapped_column(ForeignKey("participants.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConsentRecord(Base):
    """One version of coach-asserted consent. New saves add a version."""

    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    participant_id: Mapped[str] = mapped_column(ForeignKey("participants.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    basis: Mapped[str] = mapped_column(String(32), default="coach_asserted")
    asserted_by: Mapped[str] = mapped_column(String(64))
    asserted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    scope_record: Mapped[bool] = mapped_column(Boolean)
    scope_process: Mapped[bool] = mapped_column(Boolean)
    scope_retain: Mapped[bool] = mapped_column(Boolean)
    scope_export: Mapped[bool] = mapped_column(Boolean)
    basis_note: Mapped[str] = mapped_column(Text, default="")
    adult_attested: Mapped[str] = mapped_column(String(16))
    athlete_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    withdrawal_code_id: Mapped[str] = mapped_column(ForeignKey("withdrawal_codes.id"))
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    participant: Mapped[Participant] = relationship(back_populates="consents")

    __table_args__ = (
        UniqueConstraint("participant_id", "version"),
        # Check 1.7: nothing in Prototype 1 can store athlete-confirmed consent.
        CheckConstraint("athlete_confirmed = 0", name="ck_consent_never_athlete_confirmed"),
        CheckConstraint("basis = 'coach_asserted'", name="ck_consent_basis"),
        # Check 1.2: coach-asserted consent is only stored for an attested adult.
        CheckConstraint("adult_attested = 'yes'", name="ck_consent_adult_only"),
        CheckConstraint("status IN ('active','withdrawn')", name="ck_consent_status"),
    )

    def scopes(self) -> dict[str, bool]:
        return {s: bool(getattr(self, f"scope_{s}")) for s in SCOPES}


class RecordingSession(Base):
    """A coaching session (spec stage 2). Table name `sessions` per the interface."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    participant_id: Mapped[str] = mapped_column(ForeignKey("participants.id", ondelete="CASCADE"))
    session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_source: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str] = mapped_column(Text, default="")
    entry_route: Mapped[str] = mapped_column(String(32), default="existing_footage")
    stated_aim: Mapped[str] = mapped_column(String(16), default="basic")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    participant: Mapped[Participant] = relationship(back_populates="sessions")

    __table_args__ = (
        # Check 2.2: an unknown date is stored as unknown, never filled in.
        CheckConstraint(
            "(date_source = 'unknown' AND session_date IS NULL)"
            " OR (date_source IN ('entered','file_metadata') AND session_date IS NOT NULL)",
            name="ck_session_date_source",
        ),
        CheckConstraint("entry_route = 'existing_footage'", name="ck_session_entry_route"),
        CheckConstraint("stated_aim IN ('basic','enhanced','research')", name="ck_session_aim"),
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(32))
    # Kept so a withdrawal can delete every event about that participant.
    participant_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    detail: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WithdrawalLog(Base):
    """Minimal, non-identifying record that a withdrawal happened (W.2).

    Holds no participant id, pseudonym, session id or code.
    """

    __tablename__ = "withdrawal_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    withdrawn_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    outcome: Mapped[str] = mapped_column(String(32), default="deletion_pending")
    deletion_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint("outcome IN ('deletion_pending','deleted')", name="ck_withdrawal_outcome"),
    )


class WithdrawnExport(Base):
    """An export zip that was downloaded before the athlete withdrew (W.2, owner decision 2026-12-01).

    The app cannot delete a file on someone's device. It keeps this list so the
    coach is asked to delete each copy and to confirm it. Holds no participant
    id, pseudonym or code; the filename carries only the first 8 characters of a
    session id that no longer exists.
    """

    __tablename__ = "withdrawn_exports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    withdrawal_log_id: Mapped[str] = mapped_column(ForeignKey("withdrawal_log.id"), index=True)
    filename: Mapped[str] = mapped_column(String(128))
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    exported_by: Mapped[str] = mapped_column(String(64))
    include_originals: Mapped[bool] = mapped_column(Boolean, default=False)
    deletion_confirmed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deletion_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Observation(Base):
    """A frame or frame range the coach chose on one recording, with notes (spec stage 8).

    The pose estimate it refers to is the immutable pose file of `pose_run_id`
    at these frames. Region status at the frames is copied here when saved.
    Observations are added, never edited in place.
    """

    __tablename__ = "observations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    # Area A ids, kept as plain strings: Area A's withdrawal handler deletes its
    # rows before Area B deletes these.
    recording_id: Mapped[str] = mapped_column(String(64), index=True)
    pose_run_id: Mapped[str] = mapped_column(String(64), index=True)
    frame_start: Mapped[int] = mapped_column(Integer)
    frame_end: Mapped[int] = mapped_column(Integer)
    pts_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pts_seconds_start: Mapped[float | None] = mapped_column(Float, nullable=True)
    pts_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pts_seconds_end: Mapped[float | None] = mapped_column(Float, nullable=True)
    region_status: Mapped[dict] = mapped_column(JSON)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (CheckConstraint("frame_end >= frame_start", name="ck_observation_range"),)


class LandmarkCorrection(Base):
    """A coach's move of one 2D landmark on one frame (check 8.5).

    Each move is a new version; the model's output stays in the pose file and
    its position is copied here for reference.
    """

    __tablename__ = "landmark_corrections"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    recording_id: Mapped[str] = mapped_column(String(64))
    pose_run_id: Mapped[str] = mapped_column(String(64), index=True)
    frame_index: Mapped[int] = mapped_column(Integer)
    landmark_index: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    x_px: Mapped[float] = mapped_column(Float)
    y_px: Mapped[float] = mapped_column(Float)
    model_x_px: Mapped[float] = mapped_column(Float)
    model_y_px: Mapped[float] = mapped_column(Float)
    model_status: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("pose_run_id", "frame_index", "landmark_index", "version", name="uq_correction_version"),
        CheckConstraint("version >= 1", name="ck_correction_version"),
    )


class Comparison(Base):
    """Two observations placed side by side (spec stage 10, check 10.4).

    Prototype 1 has no comparability rules, so `comparability` is always
    `not_established` and no numeric difference is stored or shown.
    """

    __tablename__ = "comparisons"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    participant_id: Mapped[str] = mapped_column(ForeignKey("participants.id"), index=True)
    observation_a_id: Mapped[str] = mapped_column(ForeignKey("observations.id"))
    observation_b_id: Mapped[str] = mapped_column(ForeignKey("observations.id"))
    comparability: Mapped[str] = mapped_column(String(32), default="not_established")
    differences: Mapped[list] = mapped_column(JSON)
    limitations: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        CheckConstraint("comparability = 'not_established'", name="ck_comparison_not_established"),
        CheckConstraint("observation_a_id <> observation_b_id", name="ck_comparison_two_observations"),
    )


class ExportRecord(Base):
    """One export of a session record (spec stage 12). The file itself is not kept."""

    __tablename__ = "exports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    include_originals: Mapped[bool] = mapped_column(Boolean, default=False)
    record_sha256: Mapped[str] = mapped_column(String(64))
    files: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
