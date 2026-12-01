# Contributing to Posture Lab

These rules apply to everyone who writes or reviews code here: the user, Claude build threads, the Claude reviewer thread, and ChatGPT or any other assistant given access.

## 1. Merging
- **Only the repository owner (Ho Hung Yi, `hohungyiai`) merges to `main`.** No one else merges, force-pushes to `main`, or changes branch protection.
- Nothing merges without a **passing review** (section 3).
- The spec (`docs/spec/PROTOTYPE_1_SPEC.md`) and the never-claim list (`docs/spec/NEVER_CLAIM.md`) change only in pull requests of their own, approved by the owner.

## 2. Branches and ownership
- One writer per branch. Do not push to a branch you did not open.
- Branch prefixes:
  - `spec/…` for spec and docs changes;
  - `area-a/…` for Area A, video in and pose (`backend/media/`, `backend/pose/`, `schemas/`, `fixtures/`);
  - `area-b/…` for Area B, app and journey (`backend/records/`, `frontend/`);
  - `review/…` for tests or tooling contributed by a reviewer;
  - `ext/…` for work given to an outside assistant such as ChatGPT, on its own scope only (for example tests or docs).
- A change that crosses into the other area's folders, or changes `schemas/pose_run.schema.json`, says so at the top of the PR and needs the other area's thread to agree in a PR comment.

## 3. Review
Every pull request goes through these steps in order:

1. **Author self-check.** Fill in the PR template: which acceptance checks (by number, for example 4.2, 8.3) the PR meets, how to test them, and the never-claim checklist.
2. **Reviewer pass (required).** A reviewer that did not write the code:
   - checks each claimed acceptance check against the spec, with the fixtures;
   - runs the full test suite and the copy check;
   - reads every user-facing string, export field and doc change against `NEVER_CLAIM.md`;
   - checks the consent rules (stage 1, W.1 to W.3) are not weakened;
   - leaves a review with **"Review: pass"** or **"Review: changes needed"** and the reasons.
3. **Second reviewer (optional).** After a pass, the owner may ask ChatGPT to review. It comments on the PR on GitHub. The author answers or fixes each comment; a fix that changes behaviour goes back to step 2.
4. **Owner merges**, or not.

A reviewer comment that would require breaking `NEVER_CLAIM.md` or the scope below is answered with the reason and not done.

## 4. Scope rules (from the research archive)
- General descriptive human posture only. No weapon-specific coaching, stance optimisation, aiming analysis, performance prescriptions or corrective recommendations.
- No diagnosis, and no inference of physiology, internal loading or weight distribution from video.
- No universal ideal posture and no scoring.
- No quantitative claim without an extracted, checked source; historical figures from earlier chats do not transfer (claim C11).

## 5. Data rules
- **Never commit participant recordings, frames, pose data, names or any identifying information.** Test footage is openly licensed or made for the purpose, shows general standing or everyday movement, contains no weapons, and has its licence recorded in `fixtures/README.md`.
- No recording, frame or pose data is sent to an external service from the app or from tests.
- No secrets in the repository.

## 6. Dependencies and models
- Every new dependency and every model file gets a line in `docs/LICENSES.md` (name, version, licence, source, and for models the file hash and model-card terms) in the same PR.
- Model weights are not committed; they are downloaded by a script that checks the recorded hash.

## 7. Tests
- Each acceptance check a PR claims has a test, or a written manual test step in the PR if it is purely visual.
- Failures stay visible: a PR may not skip, disable or loosen a test to get green.
