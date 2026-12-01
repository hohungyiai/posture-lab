"""The real Area A lookup (backend.records.pose_source.area_a_lookup) against pose_runs rows.

Runs only once Area A's backend.pose.runs is in the build (PR 10).
"""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from tests.records.conftest import give_consent, make_participant, make_session

HAVE_POSE_RUNS = importlib.util.find_spec("backend.pose") is not None and importlib.util.find_spec("backend.pose.runs") is not None
pytestmark = pytest.mark.skipif(not HAVE_POSE_RUNS, reason="needs Area A's backend.pose.runs")
if HAVE_POSE_RUNS:
    # Registered on Base before the conftest engine creates the tables.
    import backend.media.models  # noqa: F401
    import backend.pose.runs  # noqa: F401

EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "examples" / "pose_run.example.json"


def test_observation_through_area_a_tables(client, db, tmp_path):
    from backend.media.models import Recording
    from backend.pose.runs import PoseRun

    pid = make_participant(client)["id"]
    give_consent(client, pid)
    sid = make_session(client, pid)["id"]
    pose_path = tmp_path / "run.json"
    shutil.copy(EXAMPLE, pose_path)
    db.add(Recording(id="rec_a", session_id=sid, original_filename="a.mp4", original_path=str(tmp_path / "a.mp4"),
                     original_sha256="0" * 64, original_size_bytes=1, media_metadata={}, created_by="t"))
    db.add(PoseRun(id="run_a", recording_id="rec_a", state="complete", pose_path=str(pose_path), created_by="t"))
    db.add(PoseRun(id="run_q", recording_id="rec_a", state="running", created_by="t"))
    db.commit()

    r = client.post("/api/observations", json={"pose_run_id": "run_a", "frame_start": 1})
    assert r.status_code == 201, r.text
    assert r.json()["recording_id"] == "rec_a" and r.json()["session_id"] == sid
    r = client.post("/api/observations", json={"pose_run_id": "run_q", "frame_start": 1})
    assert r.json()["detail"]["code"] == "pose_file_not_available"
    r = client.post("/api/observations", json={"pose_run_id": "missing", "frame_start": 1})
    assert r.status_code == 404


def test_export_through_area_a_tables(client, db, tmp_path):
    import io
    import json
    import zipfile

    from backend.media.models import Recording
    from backend.pose.runs import PoseRun

    pid = make_participant(client)["id"]
    give_consent(client, pid)
    sid = make_session(client, pid)["id"]
    original = tmp_path / "b.mp4"
    original.write_bytes(b"x")
    pose_path = tmp_path / "run_b.json"
    shutil.copy(EXAMPLE, pose_path)
    db.add(Recording(id="rec_b", session_id=sid, original_filename="b.mp4", original_path=str(original),
                     original_sha256="1" * 64, original_size_bytes=1, media_metadata={"codec": "unknown"}, created_by="t"))
    db.add(PoseRun(id="run_b", recording_id="rec_b", state="complete", pose_path=str(pose_path), created_by="t"))
    db.add(PoseRun(id="run_f", recording_id="rec_b", state="failed", failure_reason="Stopped.", created_by="t"))
    db.commit()

    r = client.post(f"/api/sessions/{sid}/export", json={})
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    rec = json.loads(z.read("session_record.json"))
    assert "pose/run_b.json" in z.namelist()
    runs = {x["pose_run_id"]: x for x in rec["recordings"][0]["pose_runs"]}
    assert runs["run_f"]["pose_file"] is None and runs["run_f"]["failure_reason"] == "Stopped."
    assert rec["recordings"][0]["original"]["sha256"] == "1" * 64


def test_withdrawal_leaves_nothing_of_the_athlete_in_any_table(client, db, tmp_path, monkeypatch):
    """Owner decision 2026-12-01: withdrawal deletes all records, not only the stored recordings."""
    import json

    from sqlalchemy import inspect, text

    from backend.db import Base
    from backend.media import withdrawal as media_withdrawal
    from backend.media.models import Recording
    from backend.pose.runs import PoseRun
    from backend.records import withdrawal

    monkeypatch.setenv("POSTURE_LAB_DATA_DIR", str(tmp_path / "data"))
    withdrawal.register_handler(media_withdrawal.delete_session_media)

    pid = make_participant(client)["id"]
    give_consent(client, pid)
    sid = make_session(client, pid)["id"]
    sid2 = make_session(client, pid)["id"]
    original = tmp_path / "c.mp4"
    original.write_bytes(b"x")
    pose_path = tmp_path / "run_c.json"
    shutil.copy(EXAMPLE, pose_path)
    db.add(Recording(id="rec_c", session_id=sid, original_filename="c.mp4", original_path=str(original),
                     original_sha256="2" * 64, original_size_bytes=1, media_metadata={}, created_by="t"))
    db.add(PoseRun(id="run_c", recording_id="rec_c", state="complete", pose_path=str(pose_path), created_by="t"))
    db.commit()
    o1 = client.post("/api/observations", json={"pose_run_id": "run_c", "frame_start": 0, "notes": "n"}).json()
    client.post("/api/corrections", json={"pose_run_id": "run_c", "frame_index": 1, "landmark_index": 15, "x_px": 10.0, "y_px": 10.0})
    o2 = client.post("/api/observations", json={"pose_run_id": "run_c", "frame_start": 1}).json()
    assert client.post("/api/comparisons", json={"observation_a": o1["observation_id"], "observation_b": o2["observation_id"]}).status_code == 201
    assert client.post(f"/api/sessions/{sid}/export", json={}).status_code == 200

    code = client.post(
        f"/api/participants/{pid}/consent",
        json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True},
    ).json()["withdrawal_code"]
    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is True

    ids = [pid, sid, sid2, "rec_c", "run_c", o1["observation_id"], o2["observation_id"]]
    with db.get_bind().connect() as conn:
        for table in inspect(conn).get_table_names():
            for row in conn.execute(text(f'SELECT * FROM "{table}"')).mappings():
                blob = json.dumps(dict(row), default=str)
                for i in ids:
                    assert i not in blob, f"{table} still holds {i}: {blob[:200]}"
    assert not original.exists() and not pose_path.exists()
    assert Base is not None
