import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from backend.pose.models import (
    MODELS,
    POSE_LANDMARKER_FULL,
    ModelHashMismatch,
    fetch_model,
    verify_model,
)


def _fake_model(tmp_path: Path, payload: bytes, recorded_hash: str):
    src = tmp_path / "src.task"
    src.write_bytes(payload)
    model = replace(POSE_LANDMARKER_FULL, sha256=recorded_hash, url=src.as_uri())
    return model, tmp_path / "models"


def test_fetch_keeps_file_when_hash_matches(tmp_path):
    payload = b"model bytes"
    model, models_dir = _fake_model(tmp_path, payload, hashlib.sha256(payload).hexdigest())
    path = fetch_model(model, models_dir)
    assert path.read_bytes() == payload
    assert verify_model(model, models_dir) == path


def test_fetch_discards_file_when_hash_differs(tmp_path):
    model, models_dir = _fake_model(tmp_path, b"tampered", "0" * 64)
    with pytest.raises(ModelHashMismatch):
        fetch_model(model, models_dir)
    assert list(models_dir.iterdir()) == []


def test_verify_rejects_changed_file(tmp_path):
    payload = b"model bytes"
    model, models_dir = _fake_model(tmp_path, payload, hashlib.sha256(payload).hexdigest())
    path = fetch_model(model, models_dir)
    path.write_bytes(b"changed")
    with pytest.raises(ModelHashMismatch):
        verify_model(model, models_dir)


def test_verify_reports_missing_model(tmp_path):
    with pytest.raises(FileNotFoundError):
        verify_model(POSE_LANDMARKER_FULL, tmp_path)


def test_every_model_has_a_licence_record():
    licences = (Path(__file__).resolve().parents[1] / "docs" / "LICENSES.md").read_text()
    for model in MODELS.values():
        assert model.sha256 in licences, f"{model.key} hash missing from docs/LICENSES.md"
