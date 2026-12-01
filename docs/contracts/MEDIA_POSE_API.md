# Area A ↔ Area B contract: recordings and pose runs

Status: **agreed in principle** between Area A (video in and pose) and Area B (app and journey) on 2026-12-01, through the coordinator. Field names may still change in Area A's pull requests 2 to 5; any change updates this file in the same pull request and is flagged to Area B. Area B's companion document is `docs/contracts/AREA_A_B_INTERFACE.md`.

The pose output file is defined by `schemas/pose_run.schema.json`. An example file is `fixtures/examples/pose_run.example.json` (**Example data, not a result**).

## 1. Layout and shared code

| Thing | Owner | Notes |
|---|---|---|
| `pyproject.toml`, `docker-compose.yml`, `Dockerfile`, CI | Area A | |
| `backend/main.py` | Area A | Mounts routers under `/api`: `backend.records.api:router` (Area B), `backend.media.api:router`, `backend.pose.api:router` (Area A). A router whose package does not exist yet is skipped. |
| `backend/db.py` | Area A | Shared `Base`, `get_engine()`, `get_db()` dependency. One SQLite file. Both areas declare tables on this `Base`. `create_app()` creates the tables at start-up, after every router is imported, so both areas' models are registered. A table whose foreign-key target is not present yet is skipped and logged. |
| `backend/config.py` | Area A | `current_user()`: who is acting, for `created_by` on every row in both areas. Reads `POSTURE_LAB_USER`; records `"unknown"` if it is not set. |
| `backend/records/` | Area B | Participants, consent, sessions, observations, comparisons, export, withdrawal. |
| `backend/media/`, `backend/pose/`, `schemas/`, `fixtures/` | Area A | |

## 2. Calls between the areas (Python)

Area A calls Area B:

- `backend.records.sessions.get_participant_id(db, session_id) -> str`, raising a `LookupError` (or a subclass) for an unknown session. The API returns 404 `session_not_found`.
- `backend.records.consent.require_scope(db, participant_id, scope)` with scope `"record"` before an upload is stored and `"process"` before any processing (person detection, pose). It raises `ConsentBlocked`, carrying `missing_scope`, `message` and `reason` (`participant_not_found`, `withdrawn`, `not_adult`, `no_consent`, `scope_not_ticked`). The API returns **403** with `{"detail": {"code": "consent_scope_missing", "message", "missing_scope", "reason"}}`; the message names the missing scope (check 1.3).
- Until `backend.records` exists, Area A's gate fails closed: gated calls return 503 `consent_records_unavailable`.

Area B calls Area A:

- Withdrawal: Area A registers a handler with `backend.records.withdrawal.register_handler(fn)`. `fn(db, participant_id, session_ids)` cancels queued and running pose runs and deletes originals, frames and pose files for those sessions. Consent is marked withdrawn before the handler runs, so the gate blocks new work meanwhile. The handler is idempotent.
- `recordings.session_id` is a foreign key to `sessions.id`.

## 3. HTTP API owned by Area A

All paths are under `/api`. Every endpoint that returns recording data, including reads, goes through the consent gate, so after a withdrawal (even while deletion is still pending) the recording is refused with 403 and `reason: "withdrawn"` (W.1). Errors use one shape:

```json
{"detail": {"code": "unsupported_codec", "message": "Plain-language reason.", "retry_possible": true}}
```

Consent blocks return 403 as described in section 2.

| Method and path | Purpose | Gate | Spec checks |
|---|---|---|---|
| `POST /sessions/{session_id}/recordings` | Upload one or more files (multipart field `files`). Returns one entry per file, each received or failed on its own. | record | 4.1 to 4.6 |
| `GET /sessions/{session_id}/recordings` | List recordings in a session. | record | 11.1, 11.2 |
| `GET /recordings/{id}` | One recording: upload state, hash, metadata, intake, quality, level reached. | record | 4.3, 5.x, 6.x |
| `GET /recordings/{id}/original` | The original file, byte-for-byte, with HTTP range support for the video element. | record | 4.2, 9.1 |
| `POST /recordings/{id}/intake` | Looks for people on frames spread evenly across the recording (section 3.4). Adds an intake run; earlier runs are kept. | process | 5.1, 5.2, 6.4 |
| `GET /recordings/{id}/frames/{frame_index}` | JPEG of one decoded frame, for subject picking. Not stored. | process | 5.2 |
| `GET /recordings/{id}/people?frame_index=N` | People detected on that frame, as boxes in pixels with an index. Nothing else about other people is stored. | process | 5.2 |
| `POST /recordings/{id}/subject` | Body `{frame_index, person_index}`. Stores the subject choice with who and when. | process | 5.2, 5.4 |
| `POST /recordings/{id}/process` | Starts a pose run. Refused with 409 while a subject choice is needed. | process | 7.x |
| `GET /recordings/{id}/progress` | Progress of the latest pose run (same shape as below). | record | 7.1 |
| `GET /recordings/{id}/pose-runs` | All pose runs for the recording, oldest first. Re-processing adds a run; nothing is overwritten. | record | 12.1 |
| `GET /pose-runs/{id}` | One pose run: state, progress, stage results, provenance. | record | 7.1 to 7.4 |
| `GET /pose-runs/{id}/pose` | The pose output file (schema above). | record | 8.x, 9.x, 12.3 |

### 3.1 Upload response (`POST /sessions/{session_id}/recordings`, 207-style body with status 200)

```json
{
  "recordings": [
    {
      "recording_id": "rec_…",
      "original_filename": "clip1.mp4",
      "upload": {"state": "received", "reason": null},
      "review_possible": "not_assessed",
      "relationship": "unknown"
    },
    {
      "recording_id": null,
      "original_filename": "broken.mov",
      "upload": {"state": "failed", "code": "unreadable_file", "reason": "The file could not be read as video. Check the file and try again.", "retry_possible": true},
      "review_possible": "no",
      "relationship": "unknown"
    }
  ],
  "note": "Each file is reviewed on its own. Relationships between files are unknown."
}
```

`upload.state` (received or failed) and `review_possible` (not_assessed, yes, no) are separate fields so the screen can show "Upload received" and "What can be reviewed" as two facts (4.5). A received upload starts as `not_assessed`.

A file is received only if it is stored, hashed and at least one video frame decodes. Otherwise it fails with a `code` (`unreadable_file`, `no_video_stream`, `unsupported_codec`, `no_frames`, `upload_failed`), a plain `reason` and `retry_possible: true`, and nothing of it is kept: no stored bytes and no recording row (4.4). One failed file does not stop the others in the same upload.

### 3.2 Recording (`GET /recordings/{id}`)

```json
{
  "recording_id": "rec_…",
  "session_id": "ses_…",
  "original_filename": "clip1.mp4",
  "created_by": "coach-1",
  "created_at": "2026-12-01T10:00:00Z",
  "upload": {"state": "received", "reason": null},
  "original": {"sha256": "…64 hex…", "size_bytes": 1234567, "read_only": true},
  "metadata": {
    "container": "mov,mp4,m4a,3gp,3g2,mj2",
    "codec": "h264",
    "width_px": 1920,
    "height_px": 1080,
    "nominal_frame_rate": 29.97,
    "duration_seconds": 12.4,
    "frame_count_reported": "unknown",
    "timestamp_source": "container_pts",
    "creation_time": "unknown",
    "device_make": "unknown",
    "device_model": "unknown",
    "lens": "unknown"
  },
  "relationship": "unknown",
  "relationship_statement": null,
  "intake": {
    "state": "not_assessed",
    "people_detected": "not_assessed",
    "subject": null
  },
  "quality": null,
  "level_reached": "not_assessed",
  "level_reason": null,
  "spatial_status": "not required for this output",
  "timing_status": "provided but unverified",
  "latest_pose_run_id": null
}
```

Rules:
- Any metadata value that could not be read is the string `"unknown"`, never 0, null or a default (4.3).
- `level_reached` is `not_assessed`, `basic` or `stored_only`, with `level_reason` in plain words when it is `stored_only` (5.1, 6.1). Enhanced and Research never appear.
- `spatial_status` and `timing_status` use the six labels of check 6.2. Spatial is `not required for this output` (Basic review makes no spatial measurement). Timing is `provided but unverified` when the container gives presentation timestamps (nothing has checked them against a reference) and `unavailable` when it gives none.
- `quality` (filled in PR 3) lists: decodable, subject detected, share of frames with the subject detected, per-region share of frames seen / inferred / unavailable, resolution and frame rate as read, and every cut-off used, each named and labelled `engineering_default: true, validated_threshold: false` (6.4). There is no overall pass/fail field (6.3).

### 3.4 Intake, people and subject

`POST /recordings/{id}/intake` checks up to 30 frames spread evenly across the recording (an engineering default, not a validated threshold) and fills `intake`, `quality`, `level_reached` and `review_possible` on the recording:

- No person on any checked frame: `level_reached: "stored_only"`, `review_possible: "no"`, with `level_reason` in plain words (5.1). `intake.subject` is `{"selection": "none_detected"}`.
- One person on every frame that has someone: `level_reached: "basic"`, `review_possible: "yes"`, `intake.subject` is `{"selection": "single_person_detected"}`.
- More than one person on any checked frame: `intake.subject_choice_needed: true`, `level_reached: "not_assessed"` until the coach picks (5.2). `intake.scope_note` says the pose model's documentation lists images with more than one person as outside its intended use. Show it with the picker.
- A file that can't be decoded for checking: `intake.state: "failed"` with `failure_reason`; the original is kept and the level is `stored_only`.

`quality` (6.4) holds counts, never a grade or a pass/fail: `decodable`, `frames_decoded`, `subject_detected`, `frames_checked`, `frames_checked_with_a_person`, `frames_checked_with_several_people`, `body_regions` (`not_assessed` until pose processing), `resolution_as_read`, `nominal_frame_rate_as_read`, and `cut_offs` (the intake method, with `engineering_default: true, validated_threshold: false`). Show shares as "3 of 30 frames checked", not as a percentage.

`GET /recordings/{id}/people?frame_index=N` returns `{"frame_index", "people": [{"person_index", "box_px": {"x0","y0","x1","y1"}}], "scope_note", "note"}`. Boxes are in pixels of the original frame and are not stored.

`POST /recordings/{id}/subject` with `{"frame_index", "person_index"}` stores `{"selection": "coach_selected", "frame_index", "person_index", "box_px", "confirmed_by", "confirmed_at"}` (5.4). Only the chosen person's box is kept. A person index not on that frame returns 422 `person_not_found`. A later choice is added; earlier ones are kept.

### 3.3 Pose run (`GET /pose-runs/{id}`, also `GET /recordings/{id}/progress`)

```json
{
  "pose_run_id": "run_…",
  "recording_id": "rec_…",
  "state": "queued | running | complete | failed | cancelled",
  "frames_done": 120,
  "frames_total": 372,
  "frames_total_source": "decoded_count | container_reported | unknown",
  "stages": {
    "pose_2d": {"state": "complete", "reason": null},
    "pose_3d_estimated": {"state": "failed", "reason": "Plain-language reason."}
  },
  "failure_reason": null,
  "provenance": {"model_name": "…", "model_version": "…", "model_file_sha256": "…", "code_version": "…", "parameters": {}},
  "created_by": "coach-1",
  "created_at": "…",
  "finished_at": null
}
```

- `POST /recordings/{id}/process` returns 202 with the new run. It is refused with 409 and a plain message when: intake has not run (`intake_needed`), the level reached is not Basic, for example no person or a subject still to pick (`not_reviewable`), or a run is already queued or running (`already_processing`).
- `state` is `queued`, `running`, `complete`, `failed` or `cancelled` (withdrawal). A run left `running` when the server stopped is marked `failed` with a reason at the next start; queued runs resume.
- `pose_file_available` is true only for a `complete` run. `GET /pose-runs/{id}/pose` otherwise returns 409 `pose_file_not_available` with the run's failure reason.
- The model is always asked for up to 4 people per frame, so `people_detected` is the real count on every frame. It is a count only; other people's landmarks are never stored.
- The subject is followed outwards (forwards and backwards) from a seed: the frame and box the coach picked on, or, with no pick, the first frame with exactly one person. On each frame the nearest person is taken only if their box centre moved no more than `max_jump_per_frame` (0.12 of the frame, an engineering default recorded in `provenance.parameters`). Otherwise the frame reads `subject_detected: "no"`, every region `unavailable`, and `failure_reason` says the person being followed was not found near their last position. Another person is never taken in their place, even when they are the only one in view.
- - `frames_done` counts frames actually processed (7.1). If the total is not known in advance, `frames_total` is `"unknown"` and the screen shows a count, not a bar.
- A failed run never hides the original or earlier runs (7.2). A failed estimated 3D stage leaves 2D available (7.3).

## 4. Status vocabulary used across both areas

| Field | Values |
|---|---|
| Landmark and region status | `seen`, `inferred`, `unavailable` |
| Recording and file relationship | `unknown` (only value in Prototype 1) |
| Level reached | `not_assessed`, `basic`, `stored_only` |
| Spatial and timing status | `not required for this output`, `unavailable`, `provided but unverified`, `verified for stated conditions`, `invalidated`, `ambiguous` |

Model scores (visibility, presence) are raw model scores. Area B shows them, if at all, labelled as raw model scores, never as accuracy, confidence in correctness or certainty (NEVER_CLAIM N6).
