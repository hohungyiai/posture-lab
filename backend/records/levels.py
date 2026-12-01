"""Mode ladder for Prototype 1 (spec section 3).

Research and Enhanced are never reachable here (checks 1.7, 6.5; NEVER_CLAIM N10).
Area A's evidence check decides between Basic and Stored only; this module caps
whatever it asks for at Basic and gives the reason in plain words.
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.records import copy

LADDER = ("stored_only", "basic", "enhanced", "research")
REACHABLE_IN_PROTOTYPE_1 = frozenset({"stored_only", "basic"})


@dataclass(frozen=True)
class LevelOutcome:
    aim: str
    reached: str
    reason: str | None


def cap_level(aim: str, evidence_level: str) -> LevelOutcome:
    """Return the level reached for a stated aim and the level the evidence supports."""
    if aim not in ("basic", "enhanced", "research"):
        raise ValueError(f"unknown aim {aim!r}")
    if evidence_level not in LADDER:
        raise ValueError(f"unknown level {evidence_level!r}")
    reached = evidence_level if evidence_level in REACHABLE_IN_PROTOTYPE_1 else "basic"
    reason = copy.LEVEL_REASON_ABOVE_BASIC.get(aim) if aim != "basic" else None
    return LevelOutcome(aim=aim, reached=reached, reason=reason)
