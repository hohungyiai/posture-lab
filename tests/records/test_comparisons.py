"""Comparison (10.1 to 10.4): side by side, differences listed, comparability not established."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from backend.records.comparisons import device_comparison
from backend.records.pose_source import PoseRunRef, get_pose_lookup, get_recording_facts
from tests.records.conftest import give_consent, make_participant, make_session

EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "examples" / "pose_run.example.json"


@pytest.fixture
def two(client, tmp_path):
    pid = make_participant(client)["id"]
    give_consent(client, pid)
    s1 = make_session(client, pid, date_source="entered", session_date="2026-11-02")["id"]
    s2 = make_session(client, pid)["id"]
    path = tmp_path / "p.json"
    shutil.copy(EXAMPLE, path)
    runs = {
        "run_1": PoseRunRef("run_1", "rec_1", s1, "complete", str(path)),
        "run_2": PoseRunRef("run_2", "rec_2", s2, "complete", str(path)),
    }
    facts = {
        "rec_1": {"original_filename": "a.mp4", "device_make": "Acme", "device_model": "X1"},
        "rec_2": {"original_filename": "b.mp4", "device_make": "unknown", "device_model": "unknown"},
    }
    client.app.dependency_overrides[get_pose_lookup] = lambda: (lambda db, rid: runs.get(rid))
    client.app.dependency_overrides[get_recording_facts] = lambda: (lambda db, rid: facts[rid])
    a = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0}).json()
    b = client.post("/api/observations", json={"pose_run_id": "run_2", "frame_start": 1}).json()
    return {"pid": pid, "a": a["observation_id"], "b": b["observation_id"], "s1": s1, "s2": s2}


def _diff(c, aspect):
    return next(d for d in c["differences"] if d["aspect"] == aspect)


def test_saved_comparison_stores_ids_result_and_limitations(client, two):
    r = client.post("/api/comparisons", json={"observation_a": two["a"], "observation_b": two["b"], "notes": "Arms at the side in both."})
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["observation_a"]["observation_id"] == two["a"] and c["observation_b"]["observation_id"] == two["b"]
    assert c["comparability"] == "not_established"
    assert "Comparability has not been established" in c["comparability_statement"]
    assert "no numeric difference" in c["limitations"]
    assert c["created_by"] == "coach-test"
    assert _diff(c, "Session date") == {"aspect": "Session date", "a": "2026-11-02", "b": "unknown", "comparison": "unknown"}
    assert _diff(c, "Device")["a"] == "Acme X1" and _diff(c, "Device")["comparison"] == "unknown"
    assert _diff(c, "Recording")["comparison"] == "differs"
    assert _diff(c, "Resolution as read")["comparison"] == "same"
    assert _diff(c, "Viewpoint") == {"aspect": "Viewpoint", "a": "unknown", "b": "unknown", "comparison": "unknown"}
    assert client.get(f"/api/comparisons/{c['comparison_id']}").json()["notes"] == "Arms at the side in both."
    listed = client.get(f"/api/participants/{two['pid']}/comparisons").json()["comparisons"]
    assert [x["comparison_id"] for x in listed] == [c["comparison_id"]]


def test_no_pose_values_or_numeric_differences_in_a_comparison(client, two):
    """10.3: nothing but source facts; no landmark positions, angles or 'change' figures."""
    c = client.get(f"/api/comparisons/preview?a={two['a']}&b={two['b']}").json()
    text = str(c["differences"]).lower()
    for banned in ("x_px", "landmark", "angle", "change", "delta", "difference"):
        assert banned not in text
    assert c["comparison_id"] is None


def test_refusals(client, two):
    assert client.post("/api/comparisons", json={"observation_a": two["a"], "observation_b": two["a"]}).json()["detail"]["code"] == "same_observation"
    assert client.post("/api/comparisons", json={"observation_a": two["a"], "observation_b": "nope"}).status_code == 404
    other = make_participant(client)["id"]
    give_consent(client, other)
    s3 = make_session(client, other)["id"]
    path = Path(client.app.dependency_overrides[get_pose_lookup]()(None, "run_1").pose_path)
    client.app.dependency_overrides[get_pose_lookup] = lambda: (lambda db, rid: PoseRunRef(rid, "rec_3", s3, "complete", str(path)))
    o3 = client.post("/api/observations", json={"pose_run_id": "run_3", "frame_start": 0}).json()["observation_id"]
    d = client.post("/api/comparisons", json={"observation_a": two["a"], "observation_b": o3}).json()["detail"]
    assert d["code"] == "different_athletes"


def test_participant_observations_span_sessions(client, two):
    obs = client.get(f"/api/participants/{two['pid']}/observations").json()["observations"]
    assert {o["session_id"] for o in obs} == {two["s1"], two["s2"]}


def test_withdrawal_deletes_comparisons(client, two, db):
    from backend.records.models import Comparison, Observation

    client.post("/api/comparisons", json={"observation_a": two["a"], "observation_b": two["b"]})
    code = client.post(f"/api/participants/{two['pid']}/consent", json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True}).json()["withdrawal_code"]
    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is True
    db.expire_all()
    assert db.query(Comparison).count() == 0 and db.query(Observation).count() == 0


def test_one_observation_names_its_athlete(client, two):
    o = client.get(f"/api/observations/{two['a']}").json()
    assert o["participant_id"] == two["pid"]
    assert client.get("/api/observations/nope").status_code == 404


def test_device_with_one_part_unknown_is_never_the_same():
    def f(make, model):
        return {"device_make": make, "device_model": model}

    assert device_comparison(f("Apple", "unknown"), f("Apple", "unknown")) == "unknown"
    assert device_comparison(f("Apple", "unknown"), f("Acme", "unknown")) == "differs"
    assert device_comparison(f("Apple", "X"), f("Apple", "X")) == "same"
    assert device_comparison(f("unknown", "X"), f("Apple", "X")) == "unknown"
