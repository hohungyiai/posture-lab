# posture-lab

Posture Lab is a web app prototype for **descriptive review of general human posture** in existing video: the original footage, a 2D skeleton, and an estimated 3D skeleton, with every failure and every inferred region shown.

It does not score posture, measure with established accuracy, diagnose, or give technique advice. See [`docs/spec/NEVER_CLAIM.md`](docs/spec/NEVER_CLAIM.md).

## Status
Spec approved 2026-12-01. Build in progress: repository skeleton and the pose output file contract are in place; upload, quality checks and pose tracking follow in later pull requests.

## Run locally
- Docker: `docker compose up --build`, then open http://127.0.0.1:8000/api/health. The first start downloads the pose model and checks its SHA-256.
- Without Docker (Python 3.12; on Linux also `libegl1`): `pip install -e '.[test]'`, `python -m scripts.fetch_models`, `uvicorn --factory backend.main:create_app`.
- Tests: `pytest -q`.

## Contracts
- [`schemas/pose_run.schema.json`](schemas/pose_run.schema.json): the pose output file; example in [`fixtures/examples/`](fixtures/examples/) (example data, not a result)
- [`docs/contracts/MEDIA_POSE_API.md`](docs/contracts/MEDIA_POSE_API.md): recordings and pose-run API between the server and the web app
- [`docs/LICENSES.md`](docs/LICENSES.md): dependencies, models and licences

## Read first
- [`docs/spec/PROTOTYPE_1_SPEC.md`](docs/spec/PROTOTYPE_1_SPEC.md): what Prototype 1 does, acceptance checks per journey stage, proposed stack, how the work splits
- [`docs/spec/NEVER_CLAIM.md`](docs/spec/NEVER_CLAIM.md): what the app must never claim
- [`CONTRIBUTING.md`](CONTRIBUTING.md): branches, review and merge rules
