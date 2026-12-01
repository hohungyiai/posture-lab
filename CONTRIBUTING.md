# Contributing to Posture Lab

These rules apply to everyone who writes or reviews code here: the user, Claude build threads, the Claude reviewer thread, and ChatGPT or any other assistant given access.

## 1. Merging
Rule set by the owner (Ho Hung Yi, `hohungyiai`) on 2026-12-01.

- **Claude merges a pull request to `main` once it has passed review** (section 3). All of these must hold on the pull request's latest commit:
  - the reviewer has posted **"Review: pass"** on that commit (any push after a pass needs a new pass);
  - every test and CI check is green;
  - no reviewer, including a second reviewer, has an open "changes needed" or an unanswered comment;
  - there is no `hold` label.
- **Exceptions that need the owner's explicit approval before merging**, whatever the review says. The owner approves by merging the pull request, by approving it on GitHub, or by saying so in the project:
  - any change to the spec (`docs/spec/PROTOTYPE_1_SPEC.md`);
  - any change to the never-claim list (`docs/spec/NEVER_CLAIM.md`);
  - any change to these merge and review rules (`CONTRIBUTING.md`).
  These files change only in pull requests of their own.
- Merges use squash merge. No one force-pushes to `main` or changes branch protection.
- The owner can always merge, block (add the `hold` label) or revert anything.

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
4. **Merge.** Claude merges once section 1's conditions hold, or the owner merges for the exceptions listed there. If the owner asked for a second review on a pull request, Claude waits for it before merging.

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
