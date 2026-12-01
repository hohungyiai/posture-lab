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
