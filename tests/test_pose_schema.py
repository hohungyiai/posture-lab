"""The pose output file contract (spec section 5) and its example file."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from scripts.make_example_pose_run import build

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "pose_run.schema.json").read_text())
EXAMPLE = json.loads((ROOT / "fixtures" / "examples" / "pose_run.example.json").read_text())
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)


def errors(doc: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors(doc)]


def test_schema_is_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_example_validates():
    assert errors(EXAMPLE) == []


def test_example_file_matches_its_generator():
    assert build() == EXAMPLE, "Run: python scripts/make_example_pose_run.py"


def test_example_is_labelled_as_example():
    assert EXAMPLE["is_example"] is True
    assert EXAMPLE["example_notice"] == "Example data, not a result"


def test_example_label_required_when_is_example():
    doc = copy.deepcopy(EXAMPLE)
    del doc["example_notice"]
    assert errors(doc)


def test_example_covers_each_status_and_failure():
    statuses = {
        r for f in EXAMPLE["frames"] for r in f["region_status"].values()
    }
    assert statuses == {"seen", "inferred", "unavailable"}
    kinds = {(f["decoded"], f["subject_detected"]) for f in EXAMPLE["frames"]}
    assert (False, "not_assessed") in kinds
    assert (True, "no") in kinds


def _first_landmark_frame(doc: dict) -> dict:
    return next(f for f in doc["frames"] if f["landmarks_2d"])


@pytest.mark.parametrize("key", ["x_px", "y_px"])
def test_unavailable_2d_landmark_cannot_carry_a_position(key):
    """N8 / 8.4: an unavailable landmark has nothing to draw."""
    doc = copy.deepcopy(EXAMPLE)
    lm = _first_landmark_frame(doc)["landmarks_2d"][0]
    lm["status"] = "unavailable"
    lm["x_px"] = lm["y_px"] = None
    assert errors(doc) == []
    lm[key] = 10.0
    assert errors(doc)


def test_unavailable_3d_landmark_cannot_carry_a_position():
    doc = copy.deepcopy(EXAMPLE)
    lm = _first_landmark_frame(doc)["landmarks_3d_estimated"][0]
    lm["status"] = "unavailable"
    lm["x"] = lm["y"] = lm["z"] = None
    assert errors(doc) == []
    lm["z"] = 0.1
    assert errors(doc)


def test_seen_landmark_needs_a_position():
    doc = copy.deepcopy(EXAMPLE)
    lm = _first_landmark_frame(doc)["landmarks_2d"][0]
    assert lm["status"] == "seen"
    lm["x_px"] = None
    assert errors(doc)


def test_estimated_3d_can_never_be_marked_validated():
    """N6 / 12.4."""
    doc = copy.deepcopy(EXAMPLE)
    doc["coordinate_frames"]["landmarks_3d_estimated"]["validated"] = True
    assert errors(doc)


def test_status_cutoffs_are_never_marked_validated():
    """6.4: cut-offs are engineering defaults."""
    doc = copy.deepcopy(EXAMPLE)
    doc["status_rules"]["validated_threshold"] = True
    assert errors(doc)


def test_status_and_raw_scores_are_separate_fields():
    lm = _first_landmark_frame(EXAMPLE)["landmarks_2d"][0]
    assert set(lm["raw_model_scores"]) == {"visibility", "presence"}
    assert lm["status"] in {"seen", "inferred", "unavailable"}


def test_failed_stage_needs_a_reason():
    """7.3: estimated 3D failure carries its reason."""
    doc = copy.deepcopy(EXAMPLE)
    doc["stages"]["pose_3d_estimated"] = {"state": "failed", "reason": None}
    assert errors(doc)
    doc["stages"]["pose_3d_estimated"]["reason"] = "Model returned no world landmarks."
    for f in doc["frames"]:
        f["landmarks_3d_estimated"] = None
    assert errors(doc) == []


def test_no_subject_frame_cannot_carry_landmarks():
    doc = copy.deepcopy(EXAMPLE)
    frame = _first_landmark_frame(doc)
    frame["subject_detected"] = "no"
    assert errors(doc)


def test_undecoded_frame_needs_a_reason():
    doc = copy.deepcopy(EXAMPLE)
    frame = next(f for f in doc["frames"] if not f["decoded"])
    frame["failure_reason"] = None
    assert errors(doc)


def test_coach_selected_subject_records_who_and_when():
    """5.4."""
    doc = copy.deepcopy(EXAMPLE)
    doc["subject"] = {"selection": "coach_selected", "frame_index": 0, "person_index": 1}
    assert errors(doc)
    doc["subject"] |= {"confirmed_by": "coach-1", "confirmed_at": "2026-12-01T10:00:00Z"}
    assert errors(doc) == []


def test_unknown_frame_rate_is_a_value_not_zero():
    """4.3: missing metadata is "unknown", never zero."""
    doc = copy.deepcopy(EXAMPLE)
    doc["video"]["nominal_frame_rate"] = "unknown"
    assert errors(doc) == []
    doc["video"]["nominal_frame_rate"] = 0
    assert errors(doc)
