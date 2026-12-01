"""Export (12.2 to 12.7), including a re-import that traces every derived value (12.7)."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from backend.records.export import get_session_media
from backend.records.pose_source import PoseRunRef, get_pose_lookup
from tests.records.conftest import give_consent, make_participant, make_session

EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "examples" / "pose_run.example.json"


@pytest.fixture
def session(client, tmp_path):
    pid = make_participant(client)["id"]
    give_consent(client, pid)
    sid = make_session(client, pid)["id"]
    doc = json.loads(EXAMPLE.read_text())
    original = tmp_path / "clip.mp4"
    original.write_bytes(b"not really a video, made for this test")
    sha = hashlib.sha256(original.read_bytes()).hexdigest()
    doc["source"]["original_sha256"] = sha
    doc["is_example"] = False
    pose_path = tmp_path / "run_1.json"
    pose_path.write_text(json.dumps(doc))
    view = {
        "recording_id": "rec_1", "session_id": sid, "original_filename": "clip 1.mp4",
        "original": {"sha256": sha, "size_bytes": original.stat().st_size, "read_only": True},
        "metadata": {"codec": "h264", "device_make": "unknown"}, "level_reached": "basic", "level_reason": None,
    }
    failed_view = {**view, "recording_id": "rec_2", "original_filename": "broken.mp4", "level_reached": "stored_only",
                   "level_reason": "No person was found on any checked frame."}
    media = [
        {"view": view, "original_path": str(original), "runs": [
            {"view": {"pose_run_id": "run_0", "state": "failed", "failure_reason": "Part of the video could not be decoded.", "stages": {}, "provenance": None}, "pose_path": None},
            {"view": {"pose_run_id": "run_1", "state": "complete", "failure_reason": None, "stages": doc["stages"], "provenance": doc["provenance"]}, "pose_path": str(pose_path)},
        ]},
        {"view": failed_view, "original_path": str(original), "runs": []},
    ]
    client.app.dependency_overrides[get_session_media] = lambda: (lambda db, s: media)
    client.app.dependency_overrides[get_pose_lookup] = lambda: (lambda db, rid: PoseRunRef(rid, "rec_1", sid, "complete", str(pose_path)) if rid == "run_1" else None)
    o = client.post("/api/observations", json={"pose_run_id": "run_1", "frame_start": 0, "frame_end": 1, "notes": "Arms by the sides."}).json()
    client.post("/api/corrections", json={"pose_run_id": "run_1", "frame_index": 1, "landmark_index": 15, "x_px": 700.0, "y_px": 400.0})
    return {"pid": pid, "sid": sid, "sha": sha, "obs": o, "pose_path": pose_path, "media": media}


def _unzip(resp):
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    return z, json.loads(z.read("session_record.json"))


def test_export_needs_export_scope_and_names_it(client, tmp_path):
    pid = make_participant(client)["id"]
    give_consent(client, pid, export=False)
    sid = make_session(client, pid)["id"]
    for body in ({}, {"include_originals": True}):
        d = client.post(f"/api/sessions/{sid}/export", json=body).json()["detail"]
        assert d["code"] == "consent_scope_missing" and d["missing_scope"] == "export"
        assert '"export"' in d["message"]


def test_export_contents_header_consent_and_units(client, session):
    r = client.post(f"/api/sessions/{session['sid']}/export", json={})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z, rec = _unzip(r)
    assert sorted(z.namelist()) == ["pose/run_1.json", "session_record.json"]  # 12.5: no originals by default
    h = rec["header"]
    assert h["statement"] == "Basic descriptive record. Not a validated measurement." and h["level"] == "basic"
    assert "research" not in json.dumps(rec).lower()  # 12.6
    assert rec["consent"]["basis"] == "coach_asserted" and rec["consent"]["athlete_confirmed"] is False
    assert rec["retention"]["retention_days"] == "not set"
    assert "px" in rec["units"]["landmarks_2d"] and rec["units"]["landmarks_3d_estimated"]["validated"] is False
    # The pose file goes out byte-for-byte, with its own units and validated: false (12.4).
    assert z.read("pose/run_1.json") == session["pose_path"].read_bytes()
    pose = json.loads(z.read("pose/run_1.json"))
    assert pose["coordinate_frames"]["landmarks_3d_estimated"]["validated"] is False
    # Failed runs and stored-only recordings are listed, not dropped (N8).
    recs = {x["recording_id"]: x for x in rec["recordings"]}
    assert recs["rec_2"]["level_reached"] == "stored_only" and recs["rec_2"]["level_reason"]
    run0 = recs["rec_1"]["pose_runs"][0]
    assert run0["state"] == "failed" and run0["pose_file"] is None and run0["failure_reason"]
    # Coach moves are their own layer; the model output is kept beside them.
    moves = rec["landmark_corrections"]["moves"]
    assert moves[0]["coach_position"] == {"x_px": 700.0, "y_px": 400.0}
    assert moves[0]["model_output"]["status"] == "inferred"
    assert "unchanged" in rec["landmark_corrections"]["note"]


def test_originals_are_a_separate_choice(client, session):
    z, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={"include_originals": True}))
    names = [n for n in z.namelist() if n.startswith("originals/")]
    assert sorted(names) == ["originals/rec_1_clip_1.mp4", "originals/rec_2_broken.mp4"]
    assert rec["header"]["originals_included"] is True
    inc = {x["recording_id"]: x["original_included"] for x in rec["recordings"]}
    assert hashlib.sha256(z.read(inc["rec_1"]["path"])).hexdigest() == session["sha"]


def test_a_chosen_original_that_is_missing_is_noted_not_skipped(client, session, tmp_path):
    """N8: Area A's review of PR 14."""
    session["media"][1]["original_path"] = str(tmp_path / "gone.mp4")
    z, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={"include_originals": True}))
    assert [n for n in z.namelist() if n.startswith("originals/")] == ["originals/rec_1_clip_1.mp4"]
    assert rec["header"]["originals_missing"] == ["rec_2"]
    rec2 = next(r for r in rec["recordings"] if r["recording_id"] == "rec_2")
    assert rec2["original_included"] is False
    assert "could not be found" in rec2["original_note"]
    # Without originals chosen, nothing is reported missing.
    _, plain = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    assert plain["header"]["originals_missing"] == []
    assert all("original_note" not in r for r in plain["recordings"])


def test_the_zip_is_written_to_a_temporary_file_and_removed_after_sending(client, session, tmp_path, monkeypatch):
    """Originals are copied from disk into a temporary zip, not built in memory, and the file is deleted once sent."""
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "spool"))
    (tmp_path / "spool").mkdir()
    r = client.post(f"/api/sessions/{session['sid']}/export", json={"include_originals": True})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert 'filename="posture-lab-session-' in r.headers["content-disposition"]
    z, _ = _unzip(r)
    info = z.getinfo("originals/rec_1_clip_1.mp4")
    assert info.compress_type == zipfile.ZIP_STORED
    assert list((tmp_path / "spool").iterdir()) == []


def test_reimport_traces_every_derived_value_to_a_source_hash_and_frame(client, session):
    """12.7"""
    z, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    recordings = {x["recording_id"]: x for x in rec["recordings"]}
    derived = rec["observations"] + rec["landmark_corrections"]["moves"]
    assert derived
    for item in derived:
        t = item["traces_to"]
        pose = json.loads(z.read(t["pose_file"]))
        # The pose file names the original by hash, and that hash is the recording's.
        assert pose["source"]["original_sha256"] == t["source_sha256"]
        assert recordings[item["recording_id"]]["original"]["sha256"] == t["source_sha256"]
        assert rec["source_hashes"][item["recording_id"]] == t["source_sha256"]
        frames = {f["frame_index"] for f in pose["frames"]}
        assert set(t["frames"]) <= frames
        assert t["provenance"]["model_file_sha256"]
    # Every run's pose file in the zip matches the hash written in the record.
    for r in rec["recordings"]:
        for run in r["pose_runs"]:
            if run["pose_file"]:
                assert hashlib.sha256(z.read(run["pose_file"]["path"])).hexdigest() == run["pose_file"]["sha256"]


def test_export_is_logged_and_listed(client, session):
    client.post(f"/api/sessions/{session['sid']}/export", json={})
    ex = client.get(f"/api/sessions/{session['sid']}/exports").json()["exports"]
    assert len(ex) == 1 and ex[0]["include_originals"] is False and len(ex[0]["record_sha256"]) == 64


def test_record_says_missing_values_may_be_null_or_unknown(client, session):
    _, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    assert "null" in rec["missing_values"] and '"unknown"' in rec["missing_values"]
    failed = next(r for r in rec["recordings"][0]["pose_runs"] if r["pose_run_id"] == "run_0")
    assert failed["pose_file"] is None and failed["pose_file_note"]


def test_example_data_is_flagged_in_the_header(client, session):
    _, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    assert rec["header"]["contains_example_data"] is False and rec["header"]["example_notice"] is None
    doc = json.loads(session["pose_path"].read_text())
    doc["is_example"] = True
    session["pose_path"].write_text(json.dumps(doc))
    _, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    assert rec["header"]["contains_example_data"] is True
    assert rec["header"]["example_notice"].startswith("Example data, not a result")


def test_a_comparison_with_another_session_says_so(client, session, db):
    from backend.records.models import Comparison, Observation

    other_sid = make_session(client, session["pid"])["id"]
    other = Observation(session_id=other_sid, recording_id="rec_9", pose_run_id="run_9", frame_start=0, frame_end=0,
                        region_status={}, notes="", created_by="coach-test")
    db.add(other)
    db.flush()
    db.add(Comparison(participant_id=session["pid"], observation_a_id=session["obs"]["observation_id"],
                      observation_b_id=other.id, comparability="not_established", differences=[], limitations="", notes="",
                      created_by="coach-test"))
    db.commit()
    _, rec = _unzip(client.post(f"/api/sessions/{session['sid']}/export", json={}))
    (c,) = rec["comparisons"]
    assert list(c["outside_this_export"]) == ["observation_b"]
    assert c["outside_this_export"]["observation_b"]["observation_id"] == other.id
    assert "another session" in c["outside_this_export"]["observation_b"]["note"]


def test_stale_temp_zips_are_swept_at_startup_and_on_withdrawal(tmp_path, monkeypatch):
    import tempfile

    from backend.records.export import sweep_temp_zips

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    mine = tmp_path / "posture-lab-export-p1-abc.zip"
    theirs = tmp_path / "posture-lab-export-p2-def.zip"
    unrelated = tmp_path / "upload-spool.bin"
    for f in (mine, theirs, unrelated):
        f.write_bytes(b"x")
    assert sweep_temp_zips("p1") == 1
    assert not mine.exists() and theirs.exists()
    assert sweep_temp_zips() == 1
    assert not theirs.exists() and unrelated.exists()


def test_withdrawal_removes_the_athletes_leftover_zip(client, session, tmp_path, monkeypatch):
    import tempfile

    from backend.records.export import TEMP_PREFIX

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    left = tmp_path / f"{TEMP_PREFIX}{session['pid']}-interrupted.zip"
    left.write_bytes(b"partial zip")
    other = tmp_path / f"{TEMP_PREFIX}someone-else-x.zip"
    other.write_bytes(b"another athlete")
    code = client.post(
        f"/api/participants/{session['pid']}/consent",
        json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True},
    ).json()["withdrawal_code"]
    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is True
    assert not left.exists()
    assert other.exists()


def test_startup_sweeps_leftover_export_zips(env, monkeypatch):
    import tempfile

    from backend.main import create_app

    monkeypatch.setattr(tempfile, "tempdir", None)
    spool = env / "tmp"
    spool.mkdir(parents=True)
    left = spool / "posture-lab-export-p1-old.zip"
    left.write_bytes(b"from before a restart")
    create_app(create_tables=False)
    assert not left.exists()


def test_a_failed_sweep_does_not_report_the_deletion_as_pending(client, session, monkeypatch):
    from backend.records import export

    def boom(_pid=None):
        raise PermissionError("temp folder not writable")

    monkeypatch.setattr(export, "sweep_temp_zips", boom)
    code = client.post(
        f"/api/participants/{session['pid']}/consent",
        json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True},
    ).json()["withdrawal_code"]
    assert client.post("/api/withdraw", json={"code": code}).json()["deleted"] is True


def _withdraw(client, pid):
    code = client.post(
        f"/api/participants/{pid}/consent",
        json={"adult_attested": "yes", "record": True, "process": True, "retain": True, "export": True},
    ).json()["withdrawal_code"]
    return client.post("/api/withdraw", json={"code": code}).json()


def test_downloaded_exports_are_listed_for_the_coach_to_delete_after_withdrawal(client, session, db):
    """Owner decision 2026-12-01: downloaded zips should be deleted at withdrawal."""
    sid, pid = session["sid"], session["pid"]
    r1 = client.post(f"/api/sessions/{sid}/export", json={})
    r2 = client.post(f"/api/sessions/{sid}/export", json={"include_originals": True})
    names = [r.headers["content-disposition"].split('filename="')[1].rstrip('"') for r in (r1, r2)]
    listed = [x["filename"] for x in client.get(f"/api/sessions/{sid}/exports").json()["exports"]]
    assert listed == names
    _, rec = _unzip(r1)
    assert "must be deleted" in rec["header"]["on_withdrawal"]

    assert client.get("/api/withdrawals/copies-to-delete").json()["withdrawals"] == []
    out = _withdraw(client, pid)
    assert out["deleted"] is True and "asked to delete" in out["message"]

    body = client.get("/api/withdrawals/copies-to-delete").json()
    (w,) = body["withdrawals"]
    assert [c["filename"] for c in w["copies"]] == names
    assert [c["include_originals"] for c in w["copies"]] == [False, True]
    assert "cannot check" in body["confirm_note"]
    # Nothing in the list names the athlete.
    assert pid not in str(body) and sid not in str(body)

    done = client.post(f"/api/withdrawals/{w['withdrawal_id']}/copies-deleted")
    assert done.status_code == 200 and done.json() == {"confirmed": 2, "confirmed_by": "coach-test"}
    assert client.get("/api/withdrawals/copies-to-delete").json()["withdrawals"] == []
    again = client.post(f"/api/withdrawals/{w['withdrawal_id']}/copies-deleted")
    assert again.status_code == 404

    from backend.records.models import WithdrawnExport

    rows = db.query(WithdrawnExport).all()
    assert {r.deletion_confirmed_by for r in rows} == {"coach-test"} and all(r.deletion_confirmed_at for r in rows)


def test_withdrawal_without_exports_lists_nothing(client, session):
    _withdraw(client, session["pid"])
    assert client.get("/api/withdrawals/copies-to-delete").json()["withdrawals"] == []
