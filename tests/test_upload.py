"""Upload, original storage, hashing and metadata: spec checks 4.1 to 4.6."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

import pytest

from backend.db import get_sessionmaker
from backend.media.models import Recording
from backend.media.probe import UNKNOWN, probe
from backend.media.storage import sha256_of, store_original


def _upload(client, session_id, *paths: Path, names: list[str] | None = None):
    files = [
        ("files", ((names or [p.name for p in paths])[i], p.read_bytes(), "video/mp4"))
        for i, p in enumerate(paths)
    ]
    return client.post(f"/api/sessions/{session_id}/recordings", files=files)


def test_4_1_several_files_in_one_upload(client, session_id, video):
    resp = _upload(client, session_id, video("a.mp4"), video("b.mp4", frames=5))
    assert resp.status_code == 200
    body = resp.json()
    assert [r["upload"]["state"] for r in body["recordings"]] == ["received", "received"]
    ids = [r["recording_id"] for r in body["recordings"]]
    assert len(set(ids)) == 2
    listed = client.get(f"/api/sessions/{session_id}/recordings").json()["recordings"]
    assert {r["recording_id"] for r in listed} == set(ids)


def test_4_2_original_kept_byte_for_byte_read_only_with_sha256(client, session_id, video):
    path = video()
    original = path.read_bytes()
    rec_id = _upload(client, session_id, path).json()["recordings"][0]["recording_id"]
    rec = client.get(f"/api/recordings/{rec_id}").json()
    assert rec["original"]["sha256"] == hashlib.sha256(original).hexdigest()
    assert rec["original"]["size_bytes"] == len(original)
    assert rec["original"]["read_only"] is True

    with get_sessionmaker()() as db:
        stored = Path(db.get(Recording, rec_id).original_path)
    # Re-hash after metadata reading (the processing done so far) gives the same value.
    assert sha256_of(stored) == rec["original"]["sha256"]
    assert stored.read_bytes() == original
    mode = stat.S_IMODE(os.stat(stored).st_mode)
    assert not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)

    served = client.get(f"/api/recordings/{rec_id}/original")
    assert served.status_code == 200
    assert served.content == original


def test_original_supports_range_requests_for_the_video_player(client, session_id, video):
    path = video()
    rec_id = _upload(client, session_id, path).json()["recordings"][0]["recording_id"]
    resp = client.get(f"/api/recordings/{rec_id}/original", headers={"Range": "bytes=0-99"})
    assert resp.status_code == 206
    assert resp.content == path.read_bytes()[:100]


def test_4_3_metadata_read_and_missing_values_are_unknown(client, session_id, video):
    rec_id = _upload(client, session_id, video(size=(160, 120), rate=25)).json()["recordings"][0][
        "recording_id"
    ]
    meta = client.get(f"/api/recordings/{rec_id}").json()["metadata"]
    assert meta["codec"] == "mpeg4"
    assert (meta["width_px"], meta["height_px"]) == (160, 120)
    assert meta["nominal_frame_rate"] == 25
    assert meta["timestamp_source"] == "container_pts"
    assert isinstance(meta["duration_seconds"], float) and meta["duration_seconds"] > 0
    # The synthetic clip carries no device, lens or creation tags.
    for key in ("device_make", "device_model", "lens", "creation_time"):
        assert meta[key] == UNKNOWN
    assert 0 not in meta.values() and None not in meta.values()


def test_4_3_device_tags_are_read_when_present(video):
    meta = probe(video("tagged.mkv", metadata={"make": "ExampleCam", "model": "X1"}))
    assert meta.device_make == "ExampleCam"
    assert meta.device_model == "X1"


def test_4_4_unreadable_file_fails_plainly_with_retry_and_no_record(client, session_id, tmp_path, env):
    junk = tmp_path / "notes.mp4"
    junk.write_bytes(b"this is not a video" * 100)
    body = _upload(client, session_id, junk).json()
    entry = body["recordings"][0]
    assert entry["recording_id"] is None
    assert entry["upload"]["state"] == "failed"
    assert entry["upload"]["retry_possible"] is True
    assert entry["upload"]["reason"]
    assert entry["review_possible"] == "no"
    assert client.get(f"/api/sessions/{session_id}/recordings").json()["recordings"] == []
    originals = env / "originals"
    assert not originals.exists() or list(originals.iterdir()) == []


def test_4_4_empty_file_fails(client, session_id, tmp_path):
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    entry = _upload(client, session_id, empty).json()["recordings"][0]
    assert entry["upload"]["state"] == "failed"


def test_4_4_one_bad_file_does_not_stop_the_others(client, session_id, video, tmp_path):
    junk = tmp_path / "junk.mov"
    junk.write_bytes(b"\x00" * 2048)
    body = _upload(client, session_id, junk, video()).json()
    assert [r["upload"]["state"] for r in body["recordings"]] == ["failed", "received"]


def test_4_4_interrupted_upload_leaves_nothing_behind(tmp_path):
    def chunks():
        yield b"partial bytes"
        raise ConnectionError("client went away")

    with pytest.raises(ConnectionError):
        store_original(chunks(), tmp_path, "rec_x", "clip.mp4")
    assert list((tmp_path / "originals").iterdir()) == []


def test_4_5_upload_received_and_review_possible_are_separate_facts(client, session_id, video):
    entry = _upload(client, session_id, video()).json()["recordings"][0]
    assert entry["upload"]["state"] == "received"
    # A received upload never implies a review is possible.
    assert entry["review_possible"] == "not_assessed"
    rec = client.get(f"/api/recordings/{entry['recording_id']}").json()
    assert rec["level_reached"] == "not_assessed"
    assert rec["review_possible"] == "not_assessed"


def test_4_6_each_file_has_unknown_relationship_and_is_reviewed_on_its_own(
    client, session_id, video
):
    body = _upload(client, session_id, video("a.mp4"), video("b.mp4")).json()
    assert {r["relationship"] for r in body["recordings"]} == {"unknown"}
    assert "reviewed on its own" in body["note"]


def test_created_by_comes_from_posture_lab_user(client, session_id, video):
    rec_id = _upload(client, session_id, video()).json()["recordings"][0]["recording_id"]
    assert client.get(f"/api/recordings/{rec_id}").json()["created_by"] == "coach-test"


def test_filename_path_parts_are_dropped(client, session_id, video):
    entry = _upload(client, session_id, video(), names=["../../etc/clip.mp4"]).json()[
        "recordings"
    ][0]
    assert entry["original_filename"] == "clip.mp4"


def test_timing_and_spatial_status_use_the_six_labels(client, session_id, video):
    rec_id = _upload(client, session_id, video()).json()["recordings"][0]["recording_id"]
    rec = client.get(f"/api/recordings/{rec_id}").json()
    labels = {
        "not required for this output",
        "unavailable",
        "provided but unverified",
        "verified for stated conditions",
        "invalidated",
        "ambiguous",
    }
    assert rec["spatial_status"] in labels
    assert rec["timing_status"] == "provided but unverified"


def test_unknown_recording_is_404(client):
    assert client.get("/api/recordings/rec_missing").status_code == 404


def test_file_over_the_size_limit_fails_plainly(client, session_id, video, monkeypatch):
    monkeypatch.setenv("POSTURE_LAB_MAX_UPLOAD_BYTES", "100")
    entry = _upload(client, session_id, video()).json()["recordings"][0]
    assert entry["upload"]["state"] == "failed"
    assert entry["upload"]["code"] == "file_too_large"
    assert entry["upload"]["retry_possible"] is True


def test_upload_spool_is_inside_the_data_folder(client, env):
    import tempfile

    assert Path(tempfile.gettempdir()).resolve().is_relative_to(env.resolve())
