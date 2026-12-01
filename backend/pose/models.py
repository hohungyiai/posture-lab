"""Pose model files: where they come from and the hash each must match.

Model weights are never committed. ``fetch_model`` downloads a file, checks its
SHA-256 against the value recorded here and in docs/LICENSES.md, and refuses
to keep a file that does not match.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelFile:
    key: str
    model_name: str
    model_version: str
    filename: str
    url: str
    sha256: str


POSE_LANDMARKER_FULL = ModelFile(
    key="pose_landmarker_full",
    model_name="MediaPipe Pose Landmarker (full)",
    model_version="float16/1",
    filename="pose_landmarker_full.task",
    url=(
        "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
        "pose_landmarker_full/float16/1/pose_landmarker_full.task"
    ),
    sha256="5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1",
)

MODELS: dict[str, ModelFile] = {POSE_LANDMARKER_FULL.key: POSE_LANDMARKER_FULL}


class ModelHashMismatch(RuntimeError):
    pass


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_path(model: ModelFile, models_dir: Path) -> Path:
    return models_dir / model.filename


def verify_model(model: ModelFile, models_dir: Path) -> Path:
    """Return the model's path if it exists and matches its recorded hash."""
    path = model_path(model, models_dir)
    if not path.exists():
        raise FileNotFoundError(
            f"{model.filename} not found in {models_dir}. Run: python scripts/fetch_models.py"
        )
    actual = sha256_file(path)
    if actual != model.sha256:
        raise ModelHashMismatch(
            f"{model.filename}: SHA-256 {actual} does not match recorded {model.sha256}"
        )
    return path


def fetch_model(model: ModelFile, models_dir: Path, url: str | None = None) -> Path:
    """Download ``model`` into ``models_dir`` unless a matching copy is already there."""
    models_dir.mkdir(parents=True, exist_ok=True)
    target = model_path(model, models_dir)
    if target.exists() and sha256_file(target) == model.sha256:
        return target

    fd, tmp_name = tempfile.mkstemp(dir=models_dir, prefix=".download-")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(url or model.url) as resp:
            for chunk in iter(lambda: resp.read(1 << 20), b""):
                out.write(chunk)
        actual = sha256_file(tmp)
        if actual != model.sha256:
            raise ModelHashMismatch(
                f"Downloaded {model.filename} has SHA-256 {actual}, expected {model.sha256}. "
                "File discarded."
            )
        tmp.replace(target)
        return target
    finally:
        tmp.unlink(missing_ok=True)
