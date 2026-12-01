"""Observations and landmark moves (8.1, 8.2, 8.5, W.2), against Area A's example pose file."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from backend.records.pose_source import PoseRunRef, get_pose_lookup
from tests.records.conftest import give_consent, make_participant, make_session

EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "examples" / "pose_run.example.json"


@pytest.fixture
def setup(client, tmp_path):
    pid = make_participant(client)["id"]
    assert give_consent(client, pid).status_code == 201
    sid = make_session(client, pid)["id"]
    pose_path = tmp_path / "run_1.json"
    shutil.copy(EXAMPLE, pose_path)
    runs = {
        "run_1": PoseRunRef("run_1", "rec_1", sid, "complete", str(pose_path)),
        "run_failed": PoseRunRef("run_failed", "rec_1", sid, "failed", None),
    }
    client.app.dependency_overrides[get_pose_lookup] = lambda: (lambda db, rid: runs.get(rid))
    return {"pid": pid, "sid": sid, "path": pose_path}


def test_observation_links_recording_frame_and_timestamp(client, setup):
    r = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 1, "notes": "  Left arm raised to the side.  "})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["recording_id"] == "rec_1" and o["pose_run_id"] == "run_1"
    assert (o["frame_start"], o["frame_end"]) == (1, 1)
    assert o["pts_start"] == 1001 and o["pts_seconds_start"] == pytest.approx(0.033367)
    assert o["notes"] == "Left arm raised to the side."
    assert o["created_by"] == "coach-test"
    rs = o["region_status"]
    assert rs["at_start"]["left_arm"] == "inferred" and rs["at_start"]["left_leg"] == "unavailable"
    assert rs["frames_in_range"] == 1

    listed = client.get("/api/recordings/rec_1/observations").json()["observations"]
    assert [x["observation_id"] for x in listed] == [o["observation_id"]]


def test_observation_range_counts_region_status_and_missing_athlete(client, setup):
    o = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0, "frame_end": 3}).json()
    rs = o["region_status"]
    assert rs["frames_in_range"] == 4
    # Frame 2 was checked and had no athlete; frame 3 was not decoded, so never checked.
    assert rs["frames_without_athlete"] == 1
    assert rs["frames_not_checked"] == 1
    assert rs["counts_by_region"]["left_leg"] == {"seen": 1, "inferred": 0, "unavailable": 3}
    assert o["pts_seconds_end"] == pytest.approx(0.1001)


@pytest.mark.parametrize(
    "body, status, code",
    [
        ({"pose_run_id": "nope", "frame_start": 0}, 404, "pose_run_not_found"),
        ({"pose_run_id": "run_failed", "frame_start": 0}, 409, "pose_file_not_available"),
        ({"pose_run_id": "run_1", "frame_start": 9}, 422, "frame_not_found"),
        ({"pose_run_id": "run_1", "frame_start": 2, "frame_end": 1}, 422, "frame_range_reversed"),
    ],
)
def test_observation_refusals(client, setup, body, status, code):
    r = client.post("/api/observations", json=body)
    assert r.status_code == status
    assert r.json()["detail"]["code"] == code
    assert r.json()["detail"]["message"]


def test_observation_needs_process_scope(client, tmp_path):
    pid = make_participant(client)["id"]
    give_consent(client, pid, process=False)
    sid = make_session(client, pid)["id"]
    path = tmp_path / "f.json"
    shutil.copy(EXAMPLE, path)
    client.app.dependency_overrides[get_pose_lookup] = lambda: (
        lambda db, rid: PoseRunRef("run_1", "rec_1", sid, "complete", str(path))
    )
    d = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0}).json()["detail"]
    assert d["code"] == "consent_scope_missing" and d["missing_scope"] == "process"


def test_moving_a_landmark_adds_versions_and_keeps_model_output(client, setup):
    before = setup["path"].read_bytes()
    body = {"pose_run_id": "run_1", "frame_index": 1, "landmark_index": 15, "x_px": 700.0, "y_px": 400.0}
    a = client.post("/api/corrections", json=body)
    assert a.status_code == 201, a.text
    b = client.post("/api/corrections", json={**body, "x_px": 710.5}).json()
    a = a.json()
    assert (a["version"], b["version"]) == (1, 2)
    assert a["model"] == {"x_px": 742.4, "y_px": a["model"]["y_px"], "status": "inferred"}
    assert b["created_by"] == "coach-test" and b["created_at"]
    # The model's output is untouched (8.5).
    assert setup["path"].read_bytes() == before
    listed = client.get("/api/pose-runs/run_1/corrections").json()["corrections"]
    assert [(c["landmark_index"], c["version"], c["x_px"]) for c in listed] == [(15, 1, 700.0), (15, 2, 710.5)]


@pytest.mark.parametrize(
    "change, status, code",
    [
        ({"landmark_index": 25}, 409, "landmark_not_drawn"),  # unavailable on frame 1
        ({"frame_index": 2}, 409, "landmark_not_drawn"),  # no athlete on frame 2
        ({"landmark_index": 40}, 422, "landmark_not_found"),
        ({"x_px": -1.0}, 422, "position_outside_frame"),
        ({"y_px": 10000.0}, 422, "position_outside_frame"),
    ],
)
def test_landmark_move_refusals(client, setup, change, status, code):
    body = {"pose_run_id": "run_1", "frame_index": 1, "landmark_index": 0, "x_px": 10.0, "y_px": 10.0, **change}
    r = client.post("/api/corrections", json=body)
    assert r.status_code == status, r.text
    assert r.json()["detail"]["code"] == code


def test_withdrawal_deletes_observations_and_moves(client, setup, db):
    from backend.records.models import LandmarkCorrection, Observation

    client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0})
    client.post("/api/corrections", json={"pose_run_id": "run_1", "frame_index": 0, "landmark_index": 0, "x_px": 5.0, "y_px": 5.0})
    give = client.post(f"/api/participants/{setup['pid']}/consent", json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True})
    code = give.json()["withdrawal_code"]
    r = client.post("/api/withdraw", json={"code": code})
    assert r.status_code == 200 and r.json()["deleted"] is True
    db.expire_all()
    assert db.query(Observation).count() == 0
    assert db.query(LandmarkCorrection).count() == 0


def test_reads_blocked_after_withdrawal_while_deletion_pending(client, setup):
    from backend.records import withdrawal

    client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0})
    code = client.post(f"/api/participants/{setup['pid']}/consent", json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True}).json()["withdrawal_code"]

    @withdrawal.register_handler
    def _fails(db, pid, sids):
        raise RuntimeError("simulated")

    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is False
    d = client.get("/api/recordings/rec_1/observations").json()["detail"]
    assert d["reason"] == "withdrawn"
    d = client.get("/api/pose-runs/run_1/corrections").json()["detail"]
    assert d["reason"] == "withdrawn"


def test_frame_not_found_names_the_runs_frame_numbers(client, setup):
    d = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 9}).json()["detail"]
    assert "frames 0 to 3" in d["message"]


def test_clashing_move_versions_return_409(client, setup, monkeypatch):
    from backend.records import review as review_mod

    body = {"pose_run_id": "run_1", "frame_index": 1, "landmark_index": 0, "x_px": 5.0, "y_px": 5.0}
    assert client.post("/api/corrections", json=body).status_code == 201
    # A second save that counted versions before the first one committed.
    monkeypatch.setattr(review_mod, "_next_version", lambda *a: 1)
    r = client.post("/api/corrections", json=body)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "move_clashed"


def test_withdrawal_drops_cached_pose_files(client, setup):
    from backend.records.pose_source import _read

    client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0})
    assert _read.cache_info().currsize >= 1
    code = client.post(f"/api/participants/{setup['pid']}/consent", json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True}).json()["withdrawal_code"]
    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is True
    assert _read.cache_info().currsize == 0
