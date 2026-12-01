"""Download the pose model files and check each against its recorded SHA-256.

Usage: python scripts/fetch_models.py [models_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

from backend.config import get_settings
from backend.pose.models import MODELS, fetch_model


def main(argv: list[str]) -> int:
    models_dir = Path(argv[1]) if len(argv) > 1 else get_settings().models_dir
    for model in MODELS.values():
        path = fetch_model(model, models_dir)
        print(f"{model.key}: {path} (sha256 {model.sha256})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
