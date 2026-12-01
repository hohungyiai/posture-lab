# Area A and Area B interface

Status: **agreed** by both build threads on 2026-12-01. Changes go through a pull request that the other area's thread agrees to in a PR comment (CONTRIBUTING.md section 2). Area A documents its own endpoints in detail in `docs/contracts/MEDIA_POSE_API.md`.

## 1. Layout
- Area A owns the root `pyproject.toml`, Docker Compose, CI, `backend/main.py` and the shared `backend/db.py` (`Base`, engine, `get_db`).
- Area B owns `backend/records/` and `frontend/`. It exposes one router, `backend.records.api.router`, which `backend/main.py` mounts at `/api`.
- Area B only uses `Base` and `get_db` from `backend/db.py`. Area A creates tables with `create_all` at startup, after the routers are imported.
- Who is acting: `backend.config.current_user()` reads `POSTURE_LAB_USER` (Area A's next pull request). Area B keeps an identical `backend.records.api.current_user` until then and switches to the shared one after.

## 2. Database
One SQLite file. Area B tables: `participants`, `withdrawal_codes`, `consent_records`, `sessions`, `audit_events`, `settings`, `withdrawal_log`. Area A's `recordings.session_id` is a foreign key to `sessions.id`.

## 3. Consent gate (Area A calls Area B)
```python
from backend.records.sessions import get_participant_id   # raises SessionNotFound
from backend.records.consent import require_scope, ConsentBlocked

pid = get_participant_id(db, session_id)
require_scope(db, pid, "record")    # before storing an upload
require_scope(db, pid, "process")   # before starting a pose run
```
`ConsentBlocked` has `missing_scope`, `reason` (`participant_not_found`, `withdrawn`, `not_adult`, `no_consent`, `scope_not_ticked`) and `message`, a plain sentence naming the missing scope. The API returns it as 403 with `{"detail": {"code": "consent_scope_missing", "message", "missing_scope", "reason"}}`. Every error from either area uses `{"detail": {"code", "message", ...}}`.

Area B gates "export" itself, and review screens read `permissions` from `GET /api/participants/{id}`.

## 4. Withdrawal (Area A registers with Area B)
```python
from backend.records.withdrawal import register_handler

@register_handler
def delete_media(db, participant_id: str, session_ids: list[str]) -> None:
    ...  # cancel queued and running pose runs, delete originals and derived files
```
Order: consent is marked withdrawn and committed first, so the gate blocks every call; then handlers run; then Area B deletes its rows and keeps a non-identifying `withdrawal_log` entry. If a handler raises, the participant stays "withdrawn, deletion pending", shows on the home screen, and `POST /api/withdrawals/retry-pending` runs the handlers again. Handlers must therefore be idempotent (Area A has confirmed theirs is).

## 5. Recording and pose API (Area A owns; the frontend calls)
| Method | Path | Notes |
|---|---|---|
| POST | `/api/sessions/{id}/recordings` | One file per call. Gated on "record". |
| GET | `/api/sessions/{id}/recordings` | |
| GET | `/api/recordings/{id}` | Metadata (missing values as `"unknown"`), sha256, level reached and reason, quality checks, spatial and timing status |
| POST | `/api/recordings/{id}/subject` | Body: `frame_index`, `person_index` |
| GET | `/api/recordings/{id}/people?frame_index=N` | Detected people with bounding boxes |
| GET | `/api/recordings/{id}/frames/{frame_index}` | JPEG |
| POST | `/api/recordings/{id}/process` | Starts a pose run. Gated on "process". Needs the subject picked first. |
| GET | `/api/recordings/{id}/progress` | Latest pose run's progress |
| GET | `/api/recordings/{id}/original` | Original file, byte-range streaming |
| GET | `/api/recordings/{id}/pose-runs` | |
| GET | `/api/pose-runs/{id}` | `frames_done`, `frames_total`, `state` |
| GET | `/api/pose-runs/{id}/pose` | The pose file (section 6) |

## 6. Pose file
Defined by Area A in `schemas/pose_run.schema.json` (spec section 5), plus:
- top-level `is_example: true | false`; the frontend shows "Example data, not a result" from this field;
- per landmark, `status` (`seen` / `inferred` / `unavailable`) kept separate from `raw_model_scores: {visibility, presence}`;
- unavailable landmarks have `null` display coordinates; the unfiltered model output is in `model_raw`, marked not for display. The frontend never draws from `model_raw`.
