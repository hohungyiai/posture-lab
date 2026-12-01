"""Original file storage: written once, hashed, set read-only (spec check 4.2).

An original is streamed to a temporary file in the destination folder while its
SHA-256 is computed, flushed to disk, then renamed into place and made
read-only. If anything fails part-way, the temporary file is removed and no
original exists, so nothing partial can be shown as complete (4.4).
"""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

READ_ONLY = stat.S_IRUSR | stat.S_IRGRP


@dataclass(frozen=True)
class StoredOriginal:
    path: Path
    sha256: str
    size_bytes: int


def originals_dir(data_dir: Path) -> Path:
    return data_dir / "originals"


def safe_suffix(filename: str | None) -> str:
    """Keep a short alphanumeric extension so players can recognise the file; drop the rest."""
    suffix = Path(filename or "").suffix.lower()
    if 1 < len(suffix) <= 6 and suffix[1:].isalnum():
        return suffix
    return ""


def store_original(
    chunks: Iterable[bytes], data_dir: Path, recording_id: str, filename: str | None
) -> StoredOriginal:
    folder = originals_dir(data_dir) / recording_id
    folder.mkdir(parents=True, exist_ok=False)
    target = folder / f"original{safe_suffix(filename)}"
    digest = hashlib.sha256()
    size = 0
    fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=".incoming-")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            for chunk in chunks:
                if not chunk:
                    continue
                digest.update(chunk)
                size += len(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, target)
        os.chmod(target, READ_ONLY)
    except BaseException:
        tmp.unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
        raise
    return StoredOriginal(path=target, sha256=digest.hexdigest(), size_bytes=size)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def delete_original(path: Path) -> None:
    """Remove an original (withdrawal path, W.2). Read-only is lifted first."""
    if path.exists():
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        path.unlink()
    folder = path.parent
    if folder.exists():
        for leftover in folder.iterdir():
            leftover.unlink()
        folder.rmdir()
