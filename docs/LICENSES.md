# Dependencies, models and licences

Every dependency and every model file is recorded here in the pull request that adds it (CONTRIBUTING section 6). Versions match `pyproject.toml`.

## Python runtime dependencies

Rule: this table lists direct dependencies (those named in `pyproject.toml`). Their own dependencies are not listed row by row; the full installed tree and its licences can be produced with `pip list` and each package's metadata. Bundled native libraries that carry obligations of their own are recorded in notes below the table.

| Name | Version | Licence | Source | Added in | Notes |
|---|---|---|---|---|---|
| fastapi | 0.165.0 | MIT | PyPI | Area A PR 1 | API |
| uvicorn | 0.55.0 | BSD-3-Clause | PyPI | Area A PR 1 | API server |
| python-multipart | 0.0.20 | Apache-2.0 | PyPI | Area A PR 1 | File upload parsing |
| SQLAlchemy | 2.0.41 | MIT | PyPI | Area A PR 1 | Shared database base |
| pydantic | 2.14.4 | MIT | PyPI | Area B PR 1 | Request validation in backend/records (imported directly) |
| av (PyAV) | 19.0.2 | BSD-3-Clause (PyAV code); bundled libraries: see note below | PyPI | Area A PR 1 | Video decoding and metadata. See "PyAV bundled libraries" below. |
| numpy | 2.2.6 | BSD-3-Clause | PyPI | Area A PR 1 | Frame arrays |
| mediapipe | 1.2.3 | Apache-2.0 | PyPI | Area A PR 1 | Pose Landmarker runtime. On Linux it needs the system library libEGL (package `libegl1`). |

### PyAV bundled libraries (checked 2026-12-01, `av==19.0.2`, Linux x86_64 wheel, Python 3.12)

- The FFmpeg 8 libraries in the wheel (libavutil, libavcodec, libavformat, libavdevice, libavfilter, libswscale, libswresample) report their licence as **LGPL version 3 or later** (`av._core.library_meta`; built with `--enable-version3`).
- The wheel also bundles **libx264 and libx265, which are GPL-2.0-or-later**, and other codec and support libraries (among them libvpx, libdav1d, libopus, libwebp, SVT-AV1, libvmaf, libvpl, GnuTLS, Nettle, GMP) under their own licences.
- So the wheel as shipped is not LGPL-only. Running it on the coach's own machine, as Prototype 1 does, is fine.
- **Giving the Docker image or the wheel to anyone else brings GPL obligations** (and the other bundled libraries' terms). That needs a licence decision first, for example building PyAV against an FFmpeg without GPL components.

## Test dependencies

| Name | Version | Licence | Source | Added in |
|---|---|---|---|---|
| pytest | 8.4.1 | MIT | PyPI | Area A PR 1 |
| httpx | 0.28.1 | BSD-3-Clause | PyPI | Area A PR 1 |
| jsonschema | 4.24.0 | MIT | PyPI | Area A PR 1 |

## Frontend dependencies (`frontend/package.json`)

Same rule as above: direct dependencies only; the full tree is in `frontend/package-lock.json`.

| Name | Version | Licence | Source | Added in | Notes |
|---|---|---|---|---|---|
| react | 18.3.1 | MIT | npm | Area B PR 2 | UI |
| react-dom | 18.3.1 | MIT | npm | Area B PR 2 | UI |
| react-router-dom | 7.18.5 | MIT | npm | Area B PR 2 | Screens and the withdrawal page route |
| vite | 6.4.6 (dev) | MIT | npm | Area B PR 2 | Dev server and build |
| @vitejs/plugin-react | 4.7.0 (dev) | MIT | npm | Area B PR 2 | |
| typescript | 5.6.3 (dev) | Apache-2.0 | npm | Area B PR 2 | |
| vitest | 5.1.0 (dev) | MIT | npm | Area B PR 2 | Screen tests |
| jsdom | 25.0.1 (dev) | MIT | npm | Area B PR 2 | Test DOM |
| @testing-library/react | 16.1.0 (dev) | MIT | npm | Area B PR 2 | |
| @testing-library/user-event | 14.5.2 (dev) | MIT | npm | Area B PR 2 | |
| @testing-library/jest-dom | 6.6.3 (dev) | MIT | npm | Area B PR 2 | |
| @types/node | 22.19.1 (dev) | MIT | npm | Area B PR 3 | Peer dependency of vitest |
| @types/react, @types/react-dom | 18.3.12, 18.3.1 (dev) | MIT | npm | Area B PR 2 | |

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
