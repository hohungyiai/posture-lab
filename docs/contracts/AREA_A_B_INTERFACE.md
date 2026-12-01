# Area A and Area B interface

Status: **agreed** by both build threads on 2026-12-01. Changes go through a pull request that the other area's thread agrees to in a PR comment (CONTRIBUTING.md section 2). Area A documents its own endpoints in detail in `docs/contracts/MEDIA_POSE_API.md`.

## 1. Layout
- Area A owns the root `pyproject.toml`, Docker Compose, CI, `backend/main.py` and the shared `backend/db.py` (`Base`, engine, `get_db`).
- Area B owns `backend/records/` and `frontend/`. It exposes one router, `backend.records.api.router`, which `backend/main.py` mounts at `/api`.
- Area B only uses `Base` and `get_db` from `backend/db.py`. Area A creates tables with `create_all` at startup, after the routers are imported.
- Who is acting: both areas use `backend.config.current_user()`, which reads `POSTURE_LAB_USER` and records `unknown` when it is not set.

## 2. Database
One SQLite file. Area B tables: `participants`, `withdrawal_codes`, `consent_records`, `sessions`, `audit_events`, `settings`, `withdrawal_log`, `observations`, `landmark_corrections`, `comparisons`, `exports`, `withdrawn_exports`. The last two keep Area A's `recording_id` and `pose_run_id` as plain strings (no foreign key), so Area A's withdrawal handler can delete its rows first; Area B deletes them by `session_id`. Area A's `recordings.session_id` is a foreign key to `sessions.id`.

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

## 7. Observations and point moves (Area B reads Area A's pose runs)
Area B reads a pose run through `backend.records.pose_source`: the `pose_runs` row (`state`, `pose_path`) and its recording's `session_id`. It only reads the pose file and never writes it.

| Method | Path | Gate | Notes |
|---|---|---|---|
| POST | `/api/observations` | process | Body `{pose_run_id, frame_start, frame_end?, notes}`. The server takes `pts`, `pts_seconds` and the region status from the pose file. A range also stores, per region, how many frames were seen, inferred or unavailable, and how many frames had no athlete. |
| GET | `/api/recordings/{id}/observations` | record | Oldest first, across all runs of the recording. |
| POST | `/api/corrections` | process | Body `{pose_run_id, frame_index, landmark_index, x_px, y_px}`. Adds a version and copies the model's position and status beside it. Refused for a point that is not drawn (`landmark_not_drawn`) or a position outside the frame. |
| GET | `/api/pose-runs/{id}/corrections` | record | Every version, by frame, landmark and version. |

Errors: 404 `pose_run_not_found`, 409 `pose_file_not_available` (run not complete), 422 `frame_not_found`, `frame_range_reversed`, `landmark_not_found`, `position_outside_frame`, 409 `move_clashed` (two saves of the same point at once), 503 `pose_runs_unavailable` (no Area A pose runs in this build).

## 8. Comparison (stage 10, Area B only)
Comparisons read Area A's recording metadata (`device_make`, `device_model`, `original_filename`) through `backend.records.pose_source.recording_facts`, plus the pose file's `video` and `provenance.model_version`. They never read landmark values.

| Method | Path | Gate | Notes |
|---|---|---|---|
| GET | `/api/comparisons/preview?a=&b=` | record | What differs between two observations of the same athlete. Nothing is saved. |
| POST | `/api/comparisons` | process | Body `{observation_a, observation_b, notes}`. Stores both ids, `comparability: "not_established"` (a database check allows no other value) and the limitations text (10.4). |
| GET | `/api/comparisons/{id}`, `/api/participants/{id}/comparisons` | record | |
| GET | `/api/observations/{id}`, `/api/participants/{id}/observations` | record | Used to choose the second observation from any session of the athlete. |

The differences listed are recording, session, session date, device, resolution and nominal frame rate as read, pose model version, viewpoint (always unknown in Prototype 1) and frames. Each is marked same, differs or unknown. A device with only its maker or model known reads "Apple, model unknown"; it is never marked same against another, and differs only when a known part differs. No numeric difference between poses is computed (10.3). Withdrawal deletes comparisons before observations.

The compare page shows each start frame through Area A's `GET /api/recordings/{id}/frames/{frame_index}`, which is gated on **process**, while comparison reads are gated on **record**. With record but not process covered, the comparison still opens and each box says the frame image could not be shown and that frame images need the process scope; the skeleton, region status and what-differs table stay.

## 9. Export (stage 12, Area B reads Area A's files)
Export reads each recording in the session through `backend.records.export.area_a_session_media`, which imports Area A's `Recording`, `recording_view`, `PoseRun`, `run_view`, `original_path` and `pose_path`. Area A changing any of those names breaks export; `tests/records/test_review_area_a.py::test_export_through_area_a_tables` runs it against Area A's real tables.

| Method | Path | Gate | Notes |
|---|---|---|---|
| POST | `/api/sessions/{id}/export` | export | Body `{include_originals: false}`. Returns `application/zip` as an attachment. Logs an `exports` row and an audit event. |
| GET | `/api/sessions/{id}/exports` | record | Earlier exports: who, when, with or without originals, the record's SHA-256 and the file list. |

The zip holds:
- `session_record.json`: header ("Basic descriptive record. Not a validated measurement."), participant pseudonym, consent basis with `athlete_confirmed: false`, retention, session, units (estimated 3D has `validated: false`), how missing values are written, every recording with its pose runs, observations and moved points (each with `traces_to` the pose file, its SHA-256, the frames and the run's provenance), comparisons and the SHA-256 of every source file.
- `pose/<pose_run_id>.json`: Area A's pose files, copied byte for byte, so the hashes in the record match (12.7). A run without a pose file is listed with a note, not left out.
- `originals/<recording_id>_<name>`: only when `include_originals` is true, because originals may show other people (12.5). Stored without compression. A chosen original whose file cannot be found is not skipped silently: the recording gets an `original_note` and its id is listed in `header.originals_missing` (N8).

The zip is written to a temporary file, with originals hashed and copied from disk in 1 MiB pieces, and streamed back; the file is deleted once sent. Only the record and the pose files are held in memory, so a 4 GiB original does not need 4 GiB of memory. The temporary file is named `posture-lab-export-<participant_id>-*.zip`; every such file is deleted at startup, and an athlete's own are deleted on withdrawal, so a download interrupted before the file was removed does not outlive the athlete's records.

The record also carries `header.contains_example_data` and `header.example_notice` ("Example data, not a result") when any pose file is example data, and each comparison lists in `outside_this_export` any observation from another session of the athlete, which is not in this export. Missing values are `null` or the string "unknown"; nothing is filled in.

Withdrawal deletes the `exports` log rows with the rest of the athlete's records (owner decision 2026-12-01: all records). Zips already downloaded must be deleted too (same decision), but the app cannot reach a file on someone's device. So, in the same transaction, withdrawal copies each export into `withdrawn_exports` (file name, when, by whom, with or without originals; no participant id, pseudonym or code). The home screen lists them under "Downloaded copies to delete" until the coach presses "I have deleted these copies", which records who confirmed and when. The page says the app cannot check that the files are gone. Every export's record also says, in `header.on_withdrawal`, that it must be deleted if the athlete withdraws.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/withdrawals/copies-to-delete` | Withdrawals with downloaded exports not yet confirmed deleted. |
| POST | `/api/withdrawals/{withdrawal_id}/copies-deleted` | Records the coach's confirmation; 404 `nothing_to_confirm` if none is waiting. |

The download's file name is rebuilt from the export log (`posture-lab-session-<first 8 of session id>-<export time>.zip`), so the list names the file the coach actually saved.
