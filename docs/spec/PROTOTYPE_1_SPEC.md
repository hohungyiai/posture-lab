# Posture Lab — Prototype 1 build spec

| | |
|---|---|
| Status | **Draft for sign-off.** No build work starts until Ho Hung Yi approves this document by merging it. |
| Date | 2026-12-01 |
| Scope | Prototype 1: existing footage (Route A), Basic mode only |
| Sources | Posture Lab research archive v0.2 (`Research_Repository/`, mainly `Updates_v0.2/`), evidence revision v0.3 (`CLAIMS_REGISTER_REVISION_v0.3.md`), journey map of 2026-12-01 and its companion doc |
| Binding companions | [`NEVER_CLAIM.md`](NEVER_CLAIM.md) and [`../../CONTRIBUTING.md`](../../CONTRIBUTING.md) |

Everything here that the archive marks as a proposal is still a proposal. Where this spec sets a number (for example a frame-coverage default), it is an engineering default chosen to make the software work, not a validated threshold, and the app must say so wherever it shows it.

---

## 1. What Prototype 1 is

A tool that lets a coach upload existing video of an adult athlete, and then review it as:

- the original video, unchanged;
- a **2D skeleton** drawn over the video;
- an **estimated 3D skeleton**, clearly labelled as estimated;

with every body region marked as **seen**, **inferred** or **unavailable**, every failure shown, and a session record that can be exported with full provenance.

It describes visible human posture. It does not measure, score, grade, compare against an ideal, diagnose, or advise on technique.

### 1.1 Out of scope for Prototype 1

| Out | Why | Where it goes |
|---|---|---|
| Guided capture (Route B), stage 3 Preparation, saved environment profiles | Later phase per the journey map | Prototype 2 |
| Enhanced mode (managed multi-recording analysis, synchronisation) | No relationship evidence handling yet | Later phase |
| Research mode and research export | No reference has been validated for this project; coach-asserted consent can never unlock it | Not reachable |
| Estimated body mesh | Archive conflict G12; adds a licensing question (SAM 3D Body custom licence) | Open question Q2 |
| Any numeric measurement shown in the UI (angles, distances, sway) | C10 not established, C11 unsupported transfer | Open question Q3 |
| Live feedback, browser capture, companion app | Deferred in archive | Later |
| Physiotherapist and administrator roles | Future personas | Later |
| Weapon detection, weapon-related events, technique feedback | Project scope rule | Never |

### 1.2 Decisions this spec builds on (made 2026-12-01)

1. Modes are named **Basic**, **Enhanced** and **Research**. "Standard" is retired.
2. **The evidence sets the mode.** The user may state an aim; the evidence check decides the level reached and explains any drop.
3. **Several files are accepted**, each with relationship "unknown", and each is reviewed as its own independent Basic recording. Nothing is synchronised or fused.
4. **The coach confirms consent on the athlete's behalf.** It is stored as coach-asserted, never as athlete-given, with these safeguards (proposed in the journey map, adopted here as build requirements, still to be reviewed by qualified personnel for PDPA):
   - blocked for anyone under 18;
   - the athlete can withdraw directly, without going through the coach;
   - coach-asserted consent never unlocks Research mode or research use.

---

## 2. Users in Prototype 1

| Role | In Prototype 1 |
|---|---|
| Coach / authorised reviewer | Primary and only signed-in user. Creates profiles, asserts consent, uploads, reviews, exports. |
| Athlete / participant | No account. Can withdraw through a withdrawal code (see 4.1). Viewing their own record is a later feature. |
| Researcher | Gets a provenance export only, not validated measurement (archive gap G9). |

Prototype 1 runs on one machine for one coach. Multi-user access control is out of scope, but every record stores who created or changed it.

---

## 3. Mode ladder in Prototype 1

| Level | Needs | Gives | Reachable in Prototype 1 |
|---|---|---|---|
| Research | Independently validated spatial and timing references, stated protocol, athlete-given consent | Research export | **No** |
| Enhanced | Several recordings with documented relationships | Multi-recording analysis | **No** |
| Basic | One readable recording, subject visible, consent covers processing | Descriptive visual review with estimated anatomy labelled | **Yes** |
| Stored only | Any accepted file | Kept as data with metadata, no posture review | **Yes** (fallback) |

If the user states an aim above Basic, the evidence check shows "Reached: Basic", with the reason in plain words (for example "Enhanced needs documented relationships between recordings; these are marked unknown").

---

## 4. The journey and its acceptance checks

Stage numbers follow the 12-stage journey map. Stage 3 is not built. Each check is written so the reviewer can test it with a fixture and a pass/fail answer. "Shown" means visible on screen without opening a developer tool.

### Stage 1 — Profile and consent (Area B)

What happens: the coach creates or selects a participant (pseudonymous ID by default) and asserts consent.

Consent record fields: `basis = coach_asserted`, `asserted_by`, `asserted_at`, `scope` (four separate ticks: record, process, retain, export), `basis_note` (for example "signed club form held offline"), `adult_attested` (yes / no / unsure), `athlete_confirmed = false`, `withdrawal_code`, `status` (active / withdrawn).

- **1.1** A participant can be created with only a pseudonymous ID. No name, date of birth or contact field is required.
- **1.2** The coach must answer "Is the athlete 18 or over?" If the answer is no or unsure, coach-asserted consent cannot be saved, and the profile exists with processing blocked. The message says why.
- **1.3** Each of the four scopes is ticked separately. Any action outside the ticked scopes is blocked with a message naming the missing scope.
- **1.4** Everywhere consent status is shown, it reads "Asserted by coach, not yet confirmed by athlete" (or equivalent wording), never "Consented".
- **1.5** With no consent asserted, uploads may be stored only if "record" is ticked; no processing runs.
- **1.6** Saving consent generates a withdrawal code and a printable notice for the athlete explaining what is held and how to withdraw.
- **1.7** No path in Prototype 1 sets `athlete_confirmed = true` or reaches Research mode. A test asserts this.

### Stage 2 — Session and entry choice (Area B)

- **2.1** A session stores participant ID, date, **date source** (entered, file metadata, unknown), optional notes, entry route (`existing_footage`) and stated aim (default Basic).
- **2.2** An unknown date is stored as unknown, never filled with today's date.
- **2.3** Only "Analyse existing footage" is offered. Guided capture is not shown or is shown as "not available yet".
- **2.4** The aim selector carries one sentence: the aim is a goal; the evidence check sets what is reached.

### Stage 4 — Import (Area A backend, Area B screens)

- **4.1** One or more files can be uploaded into a session.
- **4.2** Each original is stored byte-for-byte unchanged and read-only, with a SHA-256 hash. A test re-hashes the stored file after processing and gets the same value.
- **4.3** Codec, dimensions, nominal frame rate, duration, timestamp source and any device or lens metadata are read and stored. Anything missing is stored as `unknown`, not as zero or a default.
- **4.4** An unsupported codec, unreadable file or interrupted upload produces a plain error with a retry; no partial record is shown as complete.
- **4.5** The screen shows "Upload received" and "What can be reviewed" as two separate facts. A successful upload never implies a review will be possible.
- **4.6** With several files, each gets relationship `unknown` and the screen says each will be reviewed on its own.

### Stage 5 — Intake: subject and relationships (Area A detection, Area B screens)

- **5.1** If no person is detected in the recording, the recording drops to Stored only, with the reason shown.
- **5.2** If more than one person is detected, the coach picks the subject on a frame; until then, review is blocked for that recording. Landmarks of other people are not kept in derived data or exports.
- **5.3** The relationship between recordings defaults to `unknown` and stays unknown in Prototype 1. "I don't know" is offered as an ordinary answer. If the coach says the files were simultaneous, this is stored as their statement, and they are still reviewed independently.
- **5.4** The subject confirmation is stored on the recording with who confirmed it and when.

### Stage 6 — Evidence and quality check (Area A checks, Area B screens)

- **6.1** For each recording the screen shows: what is known, what is missing, and the level reached (Basic or Stored only) with the reason.
- **6.2** Spatial ("where") and timing ("when") status are shown separately, each with one of the six labels: not required for this output, unavailable, provided but unverified, verified for stated conditions, invalidated, ambiguous. In Prototype 1 they will mostly read "unavailable" or "not required", and that is correct.
- **6.3** There is no single pass/fail badge, tick, percentage or grade for a recording.
- **6.4** Quality checks reported per recording: decodable, subject detected, share of frames with the subject detected, which body regions are visible in how much of the recording, resolution and frame rate as read. Any cut-off used (for example "subject detected in at least N% of frames") is a named, configurable default, and the screen labels it as an engineering default, not a validated threshold.
- **6.5** If the stated aim is above Basic, the screen states the level reached and why (see section 3).

### Stage 7 — Processing (Area A)

- **7.1** Progress is real: it reflects frames processed out of total per recording. No timer-driven or fake progress bar.
- **7.2** One recording failing does not stop the others. The failure reason is shown and the original kept.
- **7.3** If the estimated 3D step fails, video and 2D stay available, and the 3D view says "Estimated 3D unavailable for this recording" with the reason.
- **7.4** Every derived file records model name, model version, model file hash, processing code version (git commit) and parameters.
- **7.5** Processing runs locally. No recording, frame or derived pose data is sent to any external service.

### Stage 8 — Observation review (Area B, using Area A data)

Definition used in Prototype 1 (archive gap G10): an **observation** is a frame or time range the coach selects on one recording, together with the pose estimate at that point, the per-region visibility status, and the coach's notes and corrections. Observations are chosen by the coach; the system does not propose them.

- **8.1** The coach can select a frame or time range and save it as an observation with notes.
- **8.2** Each observation links to recording ID, frame index and presentation timestamp. Clicking it returns to that exact frame in the original video.
- **8.3** Each body region (at least: head, trunk, left and right arm, left and right leg) shows **seen**, **inferred** or **unavailable**, in text as well as colour.
- **8.4** A hidden or low-visibility region is never drawn as if seen. Inferred landmarks use a distinct style; unavailable ones are not drawn.
- **8.5** The coach can move a 2D landmark to correct it. The correction is saved as a new version with who and when; the model's original output remains stored and viewable.
- **8.6** Observation wording is descriptive and neutral (see `NEVER_CLAIM.md`, N5).

### Stage 9 — Visual review (Area B)

- **9.1** The original video is always visible next to, or under, any derived view.
- **9.2** The coach can switch between: video only, video with 2D skeleton, estimated 3D skeleton. The estimated 3D view carries a persistent label "Estimated 3D, not a measurement".
- **9.3** The 3D view shows only landmarks the model produced for that frame, with inferred ones styled as inferred.
- **9.4** With several recordings, each plays in its own independent player. There is no shared timeline or synchronised playback.

### Stage 10 — Comparison (partly in; Area B)

No comparability rules exist yet (archive gap G11), so Prototype 1 implements the safe default only.

- **10.1** The coach can place two observations side by side (same or different recordings, same or different sessions).
- **10.2** The screen states what differs between the two (recording, session date, device if known, resolution, viewpoint known or unknown) and that comparability has not been established.
- **10.3** No numeric difference, overlay alignment, difference heat map or "change" figure is shown.
- **10.4** A saved comparison stores both observation IDs, the comparability result (`not_established` in Prototype 1) and the limitations text.

### Stage 11 — Session overview (Area B)

- **11.1** The overview lists every recording with its level reached, processing status, failures with reasons, and observations. "Every recording" means every stored recording; an upload that failed is not stored, so it is reported in the upload result and not listed here (owner decision, 2026-12-01).
- **11.2** Failed, inferred, unavailable and restricted items are listed alongside available ones, never hidden or collapsed into a count only.
- **11.3** Missing values are shown as missing. No zero, blank-as-zero, or average fills a gap.
- **11.4** The overview contains no summary score, grade, traffic light or ranking.

### Stage 12 — Save and export (Area B, using Area A provenance)

- **12.1** Every record is versioned. Re-processing with a new model version adds a new version; it never overwrites earlier derived data or corrections.
- **12.2** Export is blocked unless consent scope includes "export". The block message names the missing scope.
- **12.3** The export is a session record: a JSON file plus derived pose files, containing schema version, model and processing versions, source file hashes, provenance of every value, units for every quantity, quality flags, visibility and inferred status, missingness, consent basis (`coach_asserted`, unconfirmed) and retention status.
- **12.4** Coordinates in the export carry their units and frame: 2D landmarks in pixels of the original frame; estimated 3D in the model's own output units and coordinate convention, with the field `validated: false`.
- **12.5** Original video files are not included in the export by default (they may show bystanders). Including them is a separate, explicit choice that also needs the "export" scope.
- **12.6** No export is labelled "Research". The export header states it is a Basic descriptive record and not a validated measurement.
- **12.7** A test re-imports an export and checks that every derived value traces to a source hash and frame.

### Cross-cutting: withdrawal and retention (Area B)

- **W.1** A withdrawal page, reachable without signing in, accepts a withdrawal code. Submitting it marks consent withdrawn, stops any processing, and blocks further review and export.
- **W.2** After withdrawal, all of that participant's records are deleted: the profile, consent records, sessions, original videos, pose files, observations, moved points, comparisons, the export log and their audit entries. Prototype 1 keeps only a minimal, non-identifying log entry that a withdrawal happened and when (owner decision, 2026-12-01).
- **W.2a** Export zips that were already downloaded must be deleted too (owner decision, 2026-12-01). The app cannot delete a file on someone's device, so at withdrawal it keeps a list of those downloads (file name, when, by whom) that holds no participant id, pseudonym or code; each file name keeps the first 8 characters of the deleted session's id so the coach can match it to the zip they hold, shows the coach "Downloaded copies to delete" on the home screen, and records the coach's confirmation that they were deleted, with who and when. The screen says the app cannot check that the files are gone. Every export states that it must be deleted if the athlete withdraws.
- **W.3** Retention period is a setting with no default value hidden in code. Records past retention are flagged on the home screen.

---

## 5. Data model

Follows the archive's conceptual schema (`RECORDING_AND_SESSION_DATA_SCHEMA.md`). Prototype 1 implements: Participant, ConsentRecord, Session, Recording, PoseRun (derived data per recording per model version), Observation (with Correction versions), Comparison, Export, AuditEvent. Spatial reference and environment profile entities are not built.

Rules that apply to every table: unknown is a value, not null-as-default; nothing derived overwrites anything earlier; every row has `created_by` and `created_at`.

The shared contract between the two build areas is the **pose output file**, one per PoseRun. Area A defines it as a JSON Schema in `schemas/pose_run.schema.json` in its first pull request. Minimum contents per frame: frame index, presentation timestamp, subject detected (yes/no), per-landmark 2D position in pixels, per-landmark estimated 3D position with units and frame stated, per-landmark status (seen / inferred / unavailable), and the raw model score kept separate from the status. A model score is never presented as accuracy (see `NEVER_CLAIM.md`, N6).

---

## 6. Proposed stack

Prototype 1 is a **web app**: the coach uses it in a browser. A proposal for sign-off, chosen so it can run on one machine with permissive licences. Every dependency's licence is recorded in `docs/LICENSES.md` before its pull request can merge.

### 6.1 Where pose tracking runs: server, not browser (proposed)

| | On a server we control (proposed) | In the coach's browser |
|---|---|---|
| Same input gives the same output | Yes: one pinned model file, one runtime | No: results can vary with the device, GPU and browser version |
| Provenance (check 7.4) | Model hash, code commit and parameters recorded by the system | Depends on what the browser reports; harder to verify |
| Real progress and independent failure (7.1, 7.2) | Background worker; the coach can close the tab and come back | Tab must stay open; a long clip can stall or be killed by the browser |
| Original kept unchanged (4.2) | Stored and hashed once on upload | Still needs uploading for storage and export |
| Where footage goes | To the server. For Prototype 1 that server is the coach's own machine (Docker Compose), so footage does not leave it | Stays on the device during processing |
| Later move to hosted | Possible, but needs the PDPA review (Q7) and a hosting decision first | Would keep processing on device, at the cost of the rows above |

**Proposal:** pose tracking runs on the server, as a background worker beside the API, and Prototype 1 runs that server locally on the coach's machine. Browser-side processing is not built. The browser only draws the overlay and the estimated 3D view from the server's pose files. Hosting on a shared server is a separate decision (Q8).

| Part | Proposal | Why |
|---|---|---|
| Backend and API | Python 3.12, FastAPI | Same language as the pose models; simple to test |
| Video decoding and metadata | FFmpeg (`ffprobe`) via PyAV | Reads presentation timestamps and container metadata without changing originals |
| Pose, 2D and estimated 3D | **MediaPipe Pose Landmarker** (Apache-2.0 code; model card terms to confirm in the licence record) | One model gives 2D landmarks, per-landmark visibility and presence, and hip-centred estimated 3D "world" landmarks; runs on CPU |
| Alternative pose option | RTMPose via MMPose (Apache-2.0) for 2D, with a separate 2D-to-3D lifting model | Fallback if MediaPipe's licence terms or behaviour don't suit; more moving parts |
| Storage | SQLite (SQLAlchemy, Alembic migrations) and a local file store; originals written once and set read-only | Single machine, no server to run |
| Background jobs | One local worker process with a job table | Real per-frame progress, independent failure per recording |
| Frontend | React, TypeScript, Vite | Common, well supported |
| Video and 2D overlay | HTML video element with a canvas overlay, drawn from the pose file by frame index | Original always visible underneath |
| Estimated 3D view | three.js (MIT) | Lightweight skeleton view |
| Tests | pytest (backend), Vitest (frontend), Playwright end-to-end with fixture clips | Reviewer can run the acceptance checks |
| Packaging | Docker Compose for local run | Same setup for the builder, the reviewer and the user |

Not proposed: SAM 3D Body (custom licence, mesh deferred), OpenCap and Pose2Sim (need several calibrated cameras), any cloud pose API (data leaves the machine).

Test footage: only clips that are openly licensed or recorded for the purpose, of general standing and everyday movement, with the licence recorded in `fixtures/README.md`. No participant footage and no weapon footage in the repository.

---

## 7. How the work splits

Two build areas, each its own thread and branch prefix. They meet at the pose output file and the recording API.

### Area A — Video in and pose (`area-a/…` branches)

Owns `backend/media/`, `backend/pose/`, `schemas/pose_run.schema.json`, `fixtures/`.

Suggested pull request order:
1. Repo skeleton, Docker Compose, CI running tests, pose output JSON Schema with a hand-written example (marked as an example, not a result).
2. Upload, original storage, hashing, metadata reading (checks 4.2 to 4.4).
3. Person detection, subject selection support, quality checks (5.1, 5.2, 6.4).
4. 2D landmarks with seen / inferred / unavailable status, real progress, independent failure (7.1 to 7.4, 8.3 data side).
5. Estimated 3D with its own failure path (7.3, 12.4 data side).

### Area B — App and journey (`area-b/…` branches)

Owns `backend/records/` (participants, consent, sessions, observations, comparisons, export, withdrawal), `frontend/`.

Suggested pull request order:
1. Participant, consent and session records with the consent rules (stage 1, 2, W.1 to W.3).
2. Import and intake screens, evidence-check screen (stages 4 to 6, screens side).
3. Review workspace: video, 2D overlay, estimated 3D, observations and corrections (stages 8, 9).
4. Comparison, session overview, export (stages 10 to 12).

Until Area A's pose files exist, Area B builds against the schema's example file. Any screen that uses example data shows a visible "Example data, not a result" banner, and a test checks that the banner cannot appear in a build that has real data loaded.

Area A merges its first pull request (repo skeleton and schema) before Area B starts its second.

---

## 8. Review gate

Every pull request is reviewed against this spec and `NEVER_CLAIM.md` before it reaches the user. See `CONTRIBUTING.md` for the full rules. In short: a reviewer that did not write the code checks the acceptance checks the pull request claims to meet, runs the tests, and checks every user-facing string against `NEVER_CLAIM.md`. A second reviewer (ChatGPT, via GitHub comments) may review after the first passes. Once a pull request passes review, Claude merges it to `main`, except that changes to this spec, `NEVER_CLAIM.md` or `CONTRIBUTING.md` need the user's explicit approval.

---

## 9. Open questions for sign-off

| ID | Question | Proposed answer in this spec |
|---|---|---|
| Q1 | Is MediaPipe Pose Landmarker acceptable as the first pose model? | Yes, subject to the licence record |
| Q2 | Estimated body mesh in Prototype 1? | No, skeleton only; revisit after the usability study (C08 untested) |
| Q3 | Any numeric values (angles, distances) in the UI? | None in the UI. Raw coordinates appear only in the export, with units and `validated: false` |
| Q4 | Athlete withdrawal without an athlete account: is a withdrawal code and notice enough? | Yes for Prototype 1; athlete accounts later. The withdrawal page runs on the coach's machine, so the athlete withdraws there; accepted by the owner for Prototype 1 (2026-12-01) |
| Q5 | What happens to exports already shared when an athlete withdraws? | Decided (owner, 2026-12-01): they must be deleted. The app lists them for the coach and records the coach's confirmation (W.2a); it cannot enforce deletion of a downloaded file |
| Q6 | Retention period | Open. A setting with no hidden default; needs the PDPA review |
| Q7 | PDPA and institutional review of coach-asserted consent | Required before any real athlete footage is used. Prototype 1 is built and tested on fixture footage only until then |
| Q8 | Pose tracking in the browser or on a server, and where the server lives | Server-side processing; the server runs locally on the coach's machine for Prototype 1. Shared hosting waits for Q7 (section 6.1) |

---

## 10. Evidence boundaries this spec relies on

From the v0.3 claims revision (2026-12-01):

- **C02**: single-camera 3D is not direct depth measurement. Hence "estimated 3D" everywhere.
- **C03**: trajectory validation and joint-angle validity are different things; no blanket millimetre accuracy.
- **C06**: posture alone does not establish fatigue, force or injury risk.
- **C08**: whether 3D is more useful than 2D is untested.
- **C10**: detecting small changes is **not established**. The only MDC values found (E02, dynamic tasks, best case) average 6.0° to 6.5° and reach 16°.
- **C11**: historical figures (4.5°, 2.2 to 8.5 mm, sub-1.3 mm) are traced to their sources and **do not transfer** to this app.

No acceptance check in this spec depends on measurement accuracy, because none has been established for this app.
