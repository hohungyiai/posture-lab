"""Runtime settings, read from environment variables.

Every setting here is an engineering default chosen to make the software run.
None of them is a validated threshold.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    models_dir: Path
    database_url: str
    user: str
    max_upload_bytes: int


def get_settings() -> Settings:
    data_dir = Path(os.environ.get("POSTURE_LAB_DATA_DIR", "data")).resolve()
    models_dir = Path(os.environ.get("POSTURE_LAB_MODELS_DIR", "models")).resolve()
    database_url = os.environ.get(
        "POSTURE_LAB_DATABASE_URL", f"sqlite:///{data_dir / 'posture_lab.sqlite3'}"
    )
    user = os.environ.get("POSTURE_LAB_USER", "").strip() or "unknown"
    # Engineering default (4 GiB per file), set with POSTURE_LAB_MAX_UPLOAD_BYTES.
    max_upload_bytes = int(os.environ.get("POSTURE_LAB_MAX_UPLOAD_BYTES", str(4 * 1024**3)))
    return Settings(
        data_dir=data_dir,
        models_dir=models_dir,
        database_url=database_url,
        user=user,
        max_upload_bytes=max_upload_bytes,
    )


def current_user() -> str:
    """Who is acting, for created_by on every row. Shared by both build areas.

    Prototype 1 has one coach on one machine and no sign-in, so this is the
    POSTURE_LAB_USER environment variable. If it is not set, rows record "unknown"
    rather than an invented name.
    """
    return get_settings().user
