from __future__ import annotations

import json

from sqlalchemy.orm import Session

from backend.records.models import AuditEvent


def record(
    db: Session,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str,
    participant_id: str | None,
    detail: dict | None = None,
) -> None:
    db.add(
        AuditEvent(
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            participant_id=participant_id,
            detail=json.dumps(detail or {}, sort_keys=True, default=str),
            created_by=actor,
        )
    )
