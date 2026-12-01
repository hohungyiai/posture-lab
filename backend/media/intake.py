"""Intake: is anyone in the recording, and is a subject choice needed (5.1, 5.2, 6.4).

Runs the people detector on frames sampled evenly across the recording. The
sample size is an engineering default, not a validated threshold, and the
result says so. Only counts are kept; boxes are returned for the picker and
not stored, except the chosen subject's own box.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import av

from backend.media.frames import count_frames, read_frames, sample_indices
from backend.pose.detector import MAX_PEOPLE, PeopleDetector, PersonBox

# Engineering default: how many frames intake looks at. Not a validated threshold.
SAMPLE_COUNT = 30

MODEL_SCOPE_NOTE = (
    "More than one person is in view. The pose model's own documentation lists "
    "images with more than one person as outside its intended use."
)
NO_PERSON_REASON = (
    "No person was found in the {n} frames checked, so this recording is stored only. "
    "It can be played but not reviewed."
)
PICK_SUBJECT_REASON = "Pick the person to review on a frame before review can start."
UNDECODABLE_REASON = "The video could not be decoded for checking. The original is kept."


def run_intake(path: Path, detector: PeopleDetector, sample_count: int = SAMPLE_COUNT) -> dict[str, Any]:
    method = {
        "frames_to_check": sample_count,
        "frames_spread": "evenly across the recording, first and last included",
        "max_people_counted_per_frame": MAX_PEOPLE,
        "detector": detector.name,
        "engineering_default": True,
        "validated_threshold": False,
    }
    try:
        total = count_frames(path)
        indices = sample_indices(total, sample_count)
        counts = [
            {"frame_index": f.index, "people_detected": len(detector.detect(f.rgb))}
            for f in read_frames(path, indices)
        ]
    except (av.FFmpegError, OSError, IndexError):
        return {
            "state": "failed",
            "method": method,
            "failure_reason": UNDECODABLE_REASON,
            "people_detected": "not_assessed",
            "subject_choice_needed": False,
            "scope_note": None,
            "level_reached": "stored_only",
            "level_reason": UNDECODABLE_REASON,
            "checked_at": datetime.now(UTC).isoformat(),
        }

    with_person = sum(1 for c in counts if c["people_detected"] >= 1)
    with_several = sum(1 for c in counts if c["people_detected"] >= 2)
    if with_person == 0:
        people, level, reason = "none", "stored_only", NO_PERSON_REASON.format(n=len(counts))
    elif with_several:
        people, level, reason = "several", "not_assessed", PICK_SUBJECT_REASON
    else:
        people, level, reason = "one", "basic", None

    return {
        "state": "complete",
        "method": method,
        "failure_reason": None,
        "frames_decoded": total,
        "frames_checked": len(counts),
        "checked_frames": counts,
        "frames_with_person": with_person,
        "frames_with_several_people": with_several,
        "people_detected": people,
        "subject_choice_needed": people == "several",
        "scope_note": MODEL_SCOPE_NOTE if people == "several" else None,
        "level_reached": level,
        "level_reason": reason,
        "checked_at": datetime.now(UTC).isoformat(),
    }


def subject_record(
    frame_index: int, person_index: int, box: PersonBox, confirmed_by: str
) -> dict[str, Any]:
    return {
        "selection": "coach_selected",
        "frame_index": frame_index,
        "person_index": person_index,
        "box_px": box.as_dict(),
        "confirmed_by": confirmed_by,
        "confirmed_at": datetime.now(UTC).isoformat(),
    }
