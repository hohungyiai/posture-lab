"""Landmark names, body regions and the rules that set seen / inferred / unavailable.

The cut-offs are engineering defaults chosen to make the software work. They are
not validated thresholds, and the pose file says so in ``status_rules``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

Status = Literal["seen", "inferred", "unavailable"]

# MediaPipe Pose Landmarker's 33 landmarks, in model output order.
LANDMARK_NAMES: tuple[str, ...] = (
    "nose",
    "left_eye_inner",
    "left_eye",
    "left_eye_outer",
    "right_eye_inner",
    "right_eye",
    "right_eye_outer",
    "left_ear",
    "right_ear",
    "mouth_left",
    "mouth_right",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_pinky",
    "right_pinky",
    "left_index",
    "right_index",
    "left_thumb",
    "right_thumb",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "left_heel",
    "right_heel",
    "left_foot_index",
    "right_foot_index",
)

_IDX = {name: i for i, name in enumerate(LANDMARK_NAMES)}


def _indices(*names: str) -> tuple[int, ...]:
    return tuple(_IDX[n] for n in names)


# Body regions required by spec check 8.3. "left" and "right" are the person's own
# left and right, as MediaPipe labels them.
REGIONS: dict[str, tuple[int, ...]] = {
    "head": _indices(
        "nose", "left_eye_inner", "left_eye", "left_eye_outer", "right_eye_inner",
        "right_eye", "right_eye_outer", "left_ear", "right_ear", "mouth_left", "mouth_right",
    ),
    "trunk": _indices("left_shoulder", "right_shoulder", "left_hip", "right_hip"),
    "left_arm": _indices("left_elbow", "left_wrist", "left_pinky", "left_index", "left_thumb"),
    "right_arm": _indices("right_elbow", "right_wrist", "right_pinky", "right_index", "right_thumb"),
    "left_leg": _indices("left_knee", "left_ankle", "left_heel", "left_foot_index"),
    "right_leg": _indices("right_knee", "right_ankle", "right_heel", "right_foot_index"),
}


@dataclass(frozen=True)
class StatusRules:
    """Engineering defaults, not validated thresholds."""

    visibility_cutoff: float = 0.5
    presence_cutoff: float = 0.5

    landmark_rule: str = (
        "unavailable if the model's presence score is below presence_cutoff or missing; "
        "otherwise inferred if its visibility score is below visibility_cutoff or missing, "
        "or the point lies outside the frame; otherwise seen."
    )
    region_rule: str = (
        "seen if every landmark in the region is seen; unavailable if every landmark is "
        "unavailable; otherwise inferred."
    )

    def as_dict(self) -> dict[str, object]:
        return {
            "visibility_cutoff": self.visibility_cutoff,
            "presence_cutoff": self.presence_cutoff,
            "landmark_rule": self.landmark_rule,
            "region_rule": self.region_rule,
            "engineering_default": True,
            "validated_threshold": False,
        }


DEFAULT_RULES = StatusRules()


def landmark_status(
    visibility: float | None,
    presence: float | None,
    x_norm: float | None,
    y_norm: float | None,
    rules: StatusRules = DEFAULT_RULES,
) -> Status:
    if presence is None or presence < rules.presence_cutoff or x_norm is None or y_norm is None:
        return "unavailable"
    in_frame = 0.0 <= x_norm <= 1.0 and 0.0 <= y_norm <= 1.0
    if visibility is None or visibility < rules.visibility_cutoff or not in_frame:
        return "inferred"
    return "seen"


def region_status(statuses: Iterable[Status]) -> Status:
    values = list(statuses)
    if not values:
        return "unavailable"
    if all(s == "seen" for s in values):
        return "seen"
    if all(s == "unavailable" for s in values):
        return "unavailable"
    return "inferred"


def region_statuses(
    landmark_statuses: Mapping[int, Status] | list[Status] | None,
) -> dict[str, Status]:
    """Status of every region. With no landmarks (no subject), every region is unavailable."""
    if landmark_statuses is None:
        return {name: "unavailable" for name in REGIONS}
    lookup = (
        landmark_statuses
        if isinstance(landmark_statuses, Mapping)
        else dict(enumerate(landmark_statuses))
    )
    return {
        name: region_status(lookup.get(i, "unavailable") for i in idx)
        for name, idx in REGIONS.items()
    }
