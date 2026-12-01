# Dependencies, models and licences

Every dependency and every model file is recorded here in the pull request that adds it (CONTRIBUTING section 6). Versions match `pyproject.toml`.

## Python runtime dependencies

| Name | Version | Licence | Source | Added in | Notes |
|---|---|---|---|---|---|
| fastapi | 0.165.0 | MIT | PyPI | Area A PR 1 | API |
| uvicorn | 0.55.0 | BSD-3-Clause | PyPI | Area A PR 1 | API server |
| python-multipart | 0.0.20 | Apache-2.0 | PyPI | Area A PR 1 | File upload parsing |
| SQLAlchemy | 2.0.41 | MIT | PyPI | Area A PR 1 | Shared database base |
| pydantic | as required by fastapi 0.165.0 | MIT | PyPI | Area B PR 1 | Request validation in backend/records; installed with fastapi, imported directly |
| av (PyAV) | 19.0.2 | BSD-3-Clause | PyPI | Area A PR 1 | Video decoding and metadata. The binary wheel bundles FFmpeg shared libraries; their build licence (LGPL expected) is to be confirmed by the reviewer before any distribution beyond the coach's own machine. |
| numpy | 2.2.6 | BSD-3-Clause | PyPI | Area A PR 1 | Frame arrays |
| mediapipe | 1.2.3 | Apache-2.0 | PyPI | Area A PR 1 | Pose Landmarker runtime. Pulls in absl-py (Apache-2.0), flatbuffers (Apache-2.0), opencv-contrib-python (Apache-2.0), matplotlib (Matplotlib licence, PSF-style), sounddevice (MIT), certifi (MPL-2.0). On Linux it needs the system library libEGL (package `libegl1`). |

## Test dependencies

| Name | Version | Licence | Source | Added in |
|---|---|---|---|---|
| pytest | 8.4.1 | MIT | PyPI | Area A PR 1 |
| httpx | 0.28.1 | BSD-3-Clause | PyPI | Area A PR 1 |
| jsonschema | 4.24.0 | MIT | PyPI | Area A PR 1 |

## Model files

Weights are never committed. `scripts/fetch_models.py` downloads each file and discards it unless its SHA-256 matches the value here and in `backend/pose/models.py`.

### MediaPipe Pose Landmarker (full), float16, version 1

| | |
|---|---|
| File | `pose_landmarker_full.task` (contains `pose_detector.tflite` and `pose_landmarks_detector.tflite`) |
| Source | https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task |
| SHA-256 | `5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1` |
| Size | 9,398,198 bytes |
| Licence | Apache License 2.0, as stated on the model card "BlazePose GHUM 3D" (Google, dated 16 April 2021): https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf |
| Added in | Area A PR 1 (recorded; first used in Area A PR 4) |

The `latest` URL for the same model serves a file with a different hash, so the versioned `/1/` URL is pinned.

Model card terms that affect Prototype 1 (read 2026-12-01, quoted or closely paraphrased):

- **Out of scope per the card:** multiple people in an image; people further than about 4 m from the camera; head not visible; applications requiring metric accurate depth; any form of surveillance or identity recognition.
- **Depth:** the z coordinate "is not metric but up to scale" and is obtained from synthetic data (GHUM model fitted to 2D points). This is why the pose file labels 3D as estimated, in model output units, not established as metric, with `validated: false`.
- **Hidden points:** the card says hard-to-see points were annotated with a "best guess", and that on missing limbs the model "degrades gracefully by predicting average point location". This is why a placed landmark with a low visibility score is marked inferred, not seen.
- **Scores:** visibility and presence are model scores. They are stored as raw model scores, never as accuracy (NEVER_CLAIM N6).
- **Intended use:** the card states the model "is not intended for human life-critical decisions" and that its primary intended application is entertainment.

Consequences for later pull requests, for the reviewer to check:
1. Recordings with more than one person (check 5.2) are outside the card's stated scope. The app must keep that visible, not only ask the coach to pick a subject.
2. Nothing may present the card's own use list (which includes "3D pose measurements (angles / distances)") as a capability of this app.
