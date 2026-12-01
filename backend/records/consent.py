"""Coach-asserted consent rules (spec stage 1, decision 1.2.4).

Area A calls `require_scope` before storing an upload ("record") and before any
processing ("process"). See docs/contracts/AREA_A_B_INTERFACE.md, point 3.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.records import audit, copy
from backend.records.models import SCOPES, ConsentRecord, Participant, WithdrawalCode
from backend.records.timeutil import utcnow

# No 0/O, 1/I/L, to make the printed code easy to read back.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_GROUPS = 4
_CODE_GROUP_LEN = 4  # 16 characters, about 79 bits


class ConsentBlocked(Exception):
    """Raised when an action is outside what coach-asserted consent covers."""

    def __init__(self, missing_scope: str | None, message: str, reason: str):
        super().__init__(message)
        self.missing_scope = missing_scope
        self.message = message
        self.reason = reason


class AdultNotAttested(Exception):
    def __init__(self, answer: str):
        self.answer = answer
        self.message = copy.ADULT_BLOCKED.format(answer=answer)
        super().__init__(self.message)


def normalise_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_code(code: str) -> str:
    return hashlib.sha256(normalise_code(code).encode()).hexdigest()


def generate_code() -> str:
    chars = [secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_GROUPS * _CODE_GROUP_LEN)]
    return "-".join(
        "".join(chars[i : i + _CODE_GROUP_LEN]) for i in range(0, len(chars), _CODE_GROUP_LEN)
    )


def latest_consent(participant: Participant) -> ConsentRecord | None:
    return participant.consents[-1] if participant.consents else None


def status_text(participant: Participant) -> str:
    """The only wording used for consent status anywhere (check 1.4)."""
    if participant.deletion_pending:
        return copy.CONSENT_STATUS_DELETION_PENDING
    latest = latest_consent(participant)
    if latest is not None and latest.status == "withdrawn":
        return copy.CONSENT_STATUS_WITHDRAWN
    if participant.adult_attested in ("no", "unsure"):
        return copy.CONSENT_STATUS_NOT_ADULT
    if latest is None:
        return copy.CONSENT_STATUS_NONE
    return copy.CONSENT_STATUS_ACTIVE


def check_scope(participant: Participant | None, scope: str) -> ConsentBlocked | None:
    """Return why `scope` is blocked for this participant, or None if allowed."""
    if scope not in SCOPES:
        raise ValueError(f"unknown scope {scope!r}")
    if participant is None:
        return ConsentBlocked(scope, copy.BLOCK_NO_PARTICIPANT, "participant_not_found")
    latest = latest_consent(participant)
    if participant.deletion_pending or (latest is not None and latest.status == "withdrawn"):
        return ConsentBlocked(scope, copy.BLOCK_WITHDRAWN, "withdrawn")
    if participant.adult_attested != "yes":
        if participant.adult_attested in ("no", "unsure"):
            return ConsentBlocked(scope, copy.BLOCK_NOT_ADULT, "not_adult")
        return ConsentBlocked(scope, copy.BLOCK_NO_CONSENT.format(scope=scope), "no_consent")
    if latest is None:
        return ConsentBlocked(scope, copy.BLOCK_NO_CONSENT.format(scope=scope), "no_consent")
    if not latest.scopes()[scope]:
        return ConsentBlocked(
            scope,
            copy.BLOCK_MISSING_SCOPE.format(scope=scope, label=copy.SCOPE_LABELS[scope]),
            "scope_not_ticked",
        )
    return None


def require_scope(db: Session, participant_id: str, scope: str) -> None:
    """Raise ConsentBlocked unless `scope` is covered for this participant."""
    participant = db.get(Participant, participant_id)
    blocked = check_scope(participant, scope)
    if blocked is not None:
        raise blocked


def permissions(participant: Participant) -> dict[str, dict]:
    out = {}
    for scope in SCOPES:
        blocked = check_scope(participant, scope)
        out[scope] = {
            "allowed": blocked is None,
            "message": None if blocked is None else blocked.message,
        }
    return out


@dataclass
class SavedConsent:
    record: ConsentRecord
    code: str


def assert_consent(
    db: Session,
    participant: Participant,
    *,
    actor: str,
    adult_attested: str,
    scopes: dict[str, bool],
    basis_note: str,
) -> SavedConsent:
    """Save a new version of coach-asserted consent and issue a withdrawal code.

    Raises AdultNotAttested (after storing the answer, so processing is blocked)
    if the athlete is not confirmed as 18 or over (check 1.2).
    """
    if adult_attested not in ("yes", "no", "unsure"):
        raise ValueError("adult_attested must be yes, no or unsure")
    if set(scopes) != set(SCOPES):
        raise ValueError("all four scopes must be answered")
    blocked = check_scope(participant, "record")
    if blocked is not None and blocked.reason == "withdrawn":
        raise blocked

    previous = participant.adult_attested
    participant.adult_attested = adult_attested
    if adult_attested != "yes":
        audit.record(
            db,
            actor=actor,
            action="consent_refused_not_adult",
            entity_type="participant",
            entity_id=participant.id,
            participant_id=participant.id,
            detail={"adult_attested": adult_attested, "previous": previous},
        )
        db.commit()
        raise AdultNotAttested(adult_attested)

    code = generate_code()
    code_row = WithdrawalCode(
        participant_id=participant.id, code_hash=hash_code(code), created_by=actor
    )
    db.add(code_row)
    db.flush()

    latest = latest_consent(participant)
    record = ConsentRecord(
        participant_id=participant.id,
        version=(latest.version + 1) if latest else 1,
        basis="coach_asserted",
        asserted_by=actor,
        asserted_at=utcnow(),
        scope_record=bool(scopes["record"]),
        scope_process=bool(scopes["process"]),
        scope_retain=bool(scopes["retain"]),
        scope_export=bool(scopes["export"]),
        basis_note=basis_note,
        adult_attested="yes",
        athlete_confirmed=False,
        withdrawal_code_id=code_row.id,
        status="active",
        created_by=actor,
    )
    participant.consents.append(record)
    db.flush()
    audit.record(
        db,
        actor=actor,
        action="consent_asserted",
        entity_type="consent_record",
        entity_id=record.id,
        participant_id=participant.id,
        detail={"version": record.version, "scopes": record.scopes()},
    )
    db.commit()
    return SavedConsent(record=record, code=code)


def notice_text(participant: Participant, saved: SavedConsent, withdrawal_page: str | None) -> str:
    rec = saved.record
    lines = [
        (copy.NOTICE_SCOPE_YES if on else copy.NOTICE_SCOPE_NO).format(
            label=copy.SCOPE_LABELS[scope]
        )
        for scope, on in rec.scopes().items()
    ]
    return copy.NOTICE_TEMPLATE.format(
        pseudonym=participant.pseudonym,
        asserted_by=rec.asserted_by,
        asserted_on=rec.asserted_at.date().isoformat(),
        basis_note=rec.basis_note or copy.NOTICE_BASIS_NONE,
        scope_lines="\n".join(lines),
        withdrawal_page=withdrawal_page or copy.NOTICE_PAGE_NOT_SET,
        code=saved.code,
    )


def find_participant_by_code(db: Session, code: str) -> Participant | None:
    row = db.scalar(select(WithdrawalCode).where(WithdrawalCode.code_hash == hash_code(code)))
    return db.get(Participant, row.participant_id) if row else None
