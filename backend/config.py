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


def get_settings() -> Settings:
    data_dir = Path(os.environ.get("POSTURE_LAB_DATA_DIR", "data")).resolve()
    models_dir = Path(os.environ.get("POSTURE_LAB_MODELS_DIR", "models")).resolve()
    database_url = os.environ.get(
        "POSTURE_LAB_DATABASE_URL", f"sqlite:///{data_dir / 'posture_lab.sqlite3'}"
    )
    return Settings(data_dir=data_dir, models_dir=models_dir, database_url=database_url)
