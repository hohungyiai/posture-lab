"""Intake and subject choice: 5.1, 5.2, 5.4 and the intake part of 6.3 / 6.4.

Uses a stand-in detector so the decision logic is tested without footage of
people. The stand-in reads how many "people" a frame has from the frame's
brightness, set when the synthetic clip is made.
"""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest

from backend.media.frames import sample_indices
from backend.media.intake import MODEL_SCOPE_NOTE, run_intake
from backend.pose.detector import PersonBox, get_people_detector

LEVEL = 60  # brightness step per stand-in person


def counted_video(path: Path, people_per_frame: list[int], size=(160, 120)) -> Path:
    with av.open(str(path), mode="w") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        stream.time_base = Fraction(1, 10)
        for i, n in enumerate(people_per_frame):
            img = np.full((size[1], size[0], 3), 20 + LEVEL * n, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(img, format="rgb24")
            frame.pts = i
            for p in stream.encode(frame):
                out.mux(p)
        for p in stream.encode():
            out.mux(p)
    return path


class StandInDetector:
    name = "stand_in_for_tests"

    def detect(self, rgb: np.ndarray) -> list[PersonBox]:
        n = int(round((float(rgb.mean()) - 20) / LEVEL))
        return [PersonBox(10.0 + 40 * i, 10.0, 40.0 + 40 * i, 100.0) for i in range(max(n, 0))]


@pytest.fixture
def stand_in(client):
    client.app.dependency_overrides[get_people_detector] = lambda: StandInDetector()
    return StandInDetector()


def _upload(client, session_id, path):
    return client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    ).json()["recordings"][0]["recording_id"]


def test_sample_indices_spread_and_bounds():
    assert sample_indices(0, 30) == []
    assert sample_indices(5, 30) == [0, 1, 2, 3, 4]
    picked = sample_indices(1000, 30)
    assert len(picked) == 30 and picked[0] == 0 and picked[-1] == 999


def test_5_1_no_person_drops_to_stored_only_with_reason(client, session_id, stand_in, tmp_path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "empty.mp4", [0] * 12))
    rec = client.post(f"/api/recordings/{rec_id}/intake").json()
    assert rec["level_reached"] == "stored_only"
    assert "No person was found" in rec["level_reason"]
    assert rec["review_possible"] == "no"
    assert rec["intake"]["subject"] == {"selection": "none_detected"}
    assert rec["quality"]["subject_detected"] == "no"


def test_one_person_reaches_basic_without_a_choice(client, session_id, stand_in, tmp_path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "one.mp4", [1] * 12))
    rec = client.post(f"/api/recordings/{rec_id}/intake").json()
    assert rec["level_reached"] == "basic"
    assert rec["intake"]["subject_choice_needed"] is False
    assert rec["intake"]["subject"] == {"selection": "single_person_detected"}
    assert rec["intake"]["scope_note"] is None


def test_5_2_several_people_block_review_until_subject_chosen(
    client, session_id, stand_in, tmp_path
):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "two.mp4", [1, 2, 2, 1, 2, 1]))
    rec = client.post(f"/api/recordings/{rec_id}/intake").json()
    assert rec["intake"]["people_detected"] == "several"
    assert rec["intake"]["subject_choice_needed"] is True
    assert rec["level_reached"] == "not_assessed"
    assert rec["review_possible"] == "not_assessed"
    # The model card's scope is stated, not only a request to pick.
    assert rec["intake"]["scope_note"] == MODEL_SCOPE_NOTE

    people = client.get(f"/api/recordings/{rec_id}/people", params={"frame_index": 1}).json()
    assert [p["person_index"] for p in people["people"]] == [0, 1]
    assert people["scope_note"] == MODEL_SCOPE_NOTE
    assert "not stored" in people["note"]

    chosen = client.post(
        f"/api/recordings/{rec_id}/subject", json={"frame_index": 1, "person_index": 1}
    ).json()
    subject = chosen["intake"]["subject"]
    assert subject["selection"] == "coach_selected"
    assert (subject["frame_index"], subject["person_index"]) == (1, 1)
    assert chosen["level_reached"] == "basic"
    assert chosen["intake"]["subject_choice_needed"] is False


def test_5_4_subject_choice_records_who_and_when(client, session_id, stand_in, tmp_path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "two.mp4", [2] * 4))
    client.post(f"/api/recordings/{rec_id}/intake")
    subject = client.post(
        f"/api/recordings/{rec_id}/subject", json={"frame_index": 0, "person_index": 0}
    ).json()["intake"]["subject"]
    assert subject["confirmed_by"] == "coach-test"
    assert subject["confirmed_at"]


def test_5_2_other_peoples_data_is_not_stored(client, session_id, stand_in, tmp_path):
    from backend.db import get_sessionmaker
    from backend.media.models import Recording

    rec_id = _upload(client, session_id, counted_video(tmp_path / "two.mp4", [2] * 4))
    client.post(f"/api/recordings/{rec_id}/intake")
    client.get(f"/api/recordings/{rec_id}/people", params={"frame_index": 0})
    client.post(f"/api/recordings/{rec_id}/subject", json={"frame_index": 0, "person_index": 1})
    with get_sessionmaker()() as db:
        rec = db.get(Recording, rec_id)
        stored = repr(rec.intake_runs) + repr(rec.subject_choices)
    # Only the chosen person's box (x0 = 50) is kept; person 0's box (x0 = 10) is not.
    assert "'x0': 50.0" in stored
    assert "'x0': 10.0" not in stored


def test_choosing_a_person_who_is_not_there_is_refused(client, session_id, stand_in, tmp_path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "one.mp4", [1] * 4))
    resp = client.post(f"/api/recordings/{rec_id}/subject", json={"frame_index": 0, "person_index": 3})
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "person_not_found"


def test_intake_runs_are_kept_not_overwritten(client, session_id, stand_in, tmp_path):
    from backend.db import get_sessionmaker
    from backend.media.models import Recording

    rec_id = _upload(client, session_id, counted_video(tmp_path / "one.mp4", [1] * 4))
    client.post(f"/api/recordings/{rec_id}/intake")
    client.post(f"/api/recordings/{rec_id}/intake")
    with get_sessionmaker()() as db:
        assert len(db.get(Recording, rec_id).intake_runs) == 2


def test_6_3_6_4_quality_is_counts_with_named_defaults_and_no_verdict(
    client, session_id, stand_in, tmp_path
):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "mixed.mp4", [0, 1, 1, 0, 1]))
    quality = client.post(f"/api/recordings/{rec_id}/intake").json()["quality"]
    assert quality["frames_checked"] == 5
    assert quality["frames_checked_with_a_person"] == 3
    assert quality["resolution_as_read"] == {"width_px": 160, "height_px": 120}
    assert quality["cut_offs"]["engineering_default"] is True
    assert quality["cut_offs"]["validated_threshold"] is False
    assert quality["body_regions"] == "not_assessed"
    banned = {"pass", "fail", "score", "grade", "ok", "good", "bad", "percent"}
    assert not banned & {k.lower() for k in quality}


def test_frame_endpoint_returns_jpeg_and_404_beyond_the_end(client, session_id, tmp_path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "one.mp4", [1] * 3))
    resp = client.get(f"/api/recordings/{rec_id}/frames/2")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.content[:3] == b"\xff\xd8\xff"
    assert client.get(f"/api/recordings/{rec_id}/frames/3").status_code == 404


@pytest.mark.parametrize(
    "method,path",
    [
        ("post", "/api/recordings/{rec}/intake"),
        ("get", "/api/recordings/{rec}/frames/0"),
        ("get", "/api/recordings/{rec}/people?frame_index=0"),
    ],
)
def test_intake_and_picker_need_process_scope(client, session_id, gate, stand_in, tmp_path, method, path):
    rec_id = _upload(client, session_id, counted_video(tmp_path / "one.mp4", [1] * 3))
    gate.blocked["process"] = "scope_not_ticked"
    resp = getattr(client, method)(path.format(rec=rec_id))
    assert resp.status_code == 403
    assert resp.json()["detail"]["missing_scope"] == "process"


def test_run_intake_on_an_unreadable_file_keeps_it_stored_only(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"\x00" * 100)
    result = run_intake(bad, StandInDetector())
    assert result["state"] == "failed"
    assert result["level_reached"] == "stored_only"
    assert result["failure_reason"]
