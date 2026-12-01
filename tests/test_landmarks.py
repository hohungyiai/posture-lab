from backend.pose.landmarks import (
    DEFAULT_RULES,
    LANDMARK_NAMES,
    REGIONS,
    landmark_status,
    region_status,
    region_statuses,
)


def test_33_landmarks_and_the_six_required_regions():
    assert len(LANDMARK_NAMES) == 33
    assert set(REGIONS) == {"head", "trunk", "left_arm", "right_arm", "left_leg", "right_leg"}
    covered = {i for idx in REGIONS.values() for i in idx}
    # Shoulders and hips are trunk; every landmark belongs to a region.
    assert covered == set(range(33))


def test_landmark_status_rules():
    assert landmark_status(0.9, 0.9, 0.5, 0.5) == "seen"
    assert landmark_status(0.1, 0.9, 0.5, 0.5) == "inferred"
    assert landmark_status(0.9, 0.9, 1.2, 0.5) == "inferred"  # outside the frame
    assert landmark_status(0.9, 0.1, 0.5, 0.5) == "unavailable"
    assert landmark_status(None, 0.9, 0.5, 0.5) == "inferred"
    assert landmark_status(0.9, None, 0.5, 0.5) == "unavailable"
    assert landmark_status(0.9, 0.9, None, None) == "unavailable"


def test_region_status_rules():
    assert region_status(["seen", "seen"]) == "seen"
    assert region_status(["seen", "inferred"]) == "inferred"
    assert region_status(["seen", "unavailable"]) == "inferred"
    assert region_status(["unavailable", "unavailable"]) == "unavailable"
    assert region_status([]) == "unavailable"


def test_no_subject_means_every_region_unavailable():
    assert set(region_statuses(None).values()) == {"unavailable"}


def test_rules_are_labelled_engineering_defaults():
    d = DEFAULT_RULES.as_dict()
    assert d["engineering_default"] is True
    assert d["validated_threshold"] is False
