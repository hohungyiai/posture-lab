# Things Posture Lab must never claim

Binding on every pull request, every user-facing string, every export and every document in this repository. The reviewer checks each pull request against this list. "Claim" covers screen text, labels, tooltips, icons, colours used as verdicts, export fields, file names, README text and commit or PR descriptions that describe the app's abilities.

Date: 2026-12-01. Evidence references are to the Posture Lab claims register (v0.1, revised v0.3).

## N1. No scores, grades or verdicts on posture
No score, grade, rating, rank, percentage, star, traffic light, pass/fail, "good", "bad", "correct", "incorrect", "ideal", "optimal" or "improved" applied to a person's posture, movement or session. No universal ideal posture. Differences are described, never judged.

## N2. No weapon technique or performance advice
No stance optimisation, aiming analysis, shooting performance, technique coaching, corrective recommendations or prescriptions of any kind. No weapon detection or weapon-event fields. The app describes general human posture only.

## N3. No accuracy or precision figures for the app
No figure in millimetres, centimetres, degrees, pixels or percent presented as the app's accuracy, precision, error or resolution. None has been established for this app.
Specifically, never cite these as app accuracy (C11, all traced and non-transferable):
- "4.5° joint-angle error" (E01, OpenCap, two calibrated phones, dynamic tasks);
- "2.2–8.5 mm CoP error" (E05, multi-view inverse dynamics, model-estimated CoP);
- "sub-1.3 mm pelvic trajectory" (E03, eight synchronised lab cameras).
No words such as "precise", "accurate to", "lab-grade", "clinical-grade", "millimetre", "validated" or "certified" describing the app's output.

## N4. No claim to detect small changes
No claim that the app can detect minute, subtle or small changes, drift, sway changes, fatigue onset, or improvement over time (C10: not established; the only MDC values found are 6.0° to 6.5° on average, up to 16°, in best-case dynamic tasks).

## N5. No judgemental wording for differences
Comparisons say "differs", "is shown", "not comparable". Never "deviation", "error", "fault", "mistake", "off", "wrong" or "should" when describing a person's posture.

## N6. Estimated 3D is never a measurement
Single-camera 3D is estimated, not measured depth (C02). Always "estimated 3D". Never "measured", "true", "actual", "real 3D", "depth measurement" or "reconstruction" without "estimated".
A model score (confidence, visibility, presence) is never shown or exported as accuracy, probability of correctness or certainty. It is stored and labelled as a raw model score.

## N7. No inferences beyond visible geometry
No diagnosis, injury risk, fatigue, force, load, muscle activity, balance quality, weight distribution, centre of pressure, or centre of mass presented as observed (C06; measurement definitions: CoP is not observable from RGB, CoM is model-based).

## N8. No hidden failures or invented values
- No fake progress or completion indicators.
- No missing value shown as zero, blank-as-zero, an average or an unlabelled interpolation.
- No inferred landmark drawn as if seen; no unavailable landmark drawn at all.
- No failed recording, region or step left out of the overview or export.
- No example, synthetic or fixture data shown without a visible "Example data, not a result" label.

## N9. No synchronisation or fusion that hasn't been verified
Recordings not verified as simultaneous are never played on a shared timeline, aligned, or combined into one measurement. Recordings from different times are never fused.

## N10. No upgrade of mode or consent by wording
- Prototype 1 never labels anything Enhanced or Research.
- An upload being accepted never implies a review is possible.
- Coach-asserted consent is never shown as "consented" or as the athlete's own consent, and never unlocks research use or Research mode.

## N11. No novelty, compliance or usefulness claims
No claim that the app is novel or first of its kind (C09: broad prior art), PDPA-compliant or legally reviewed (not yet reviewed), or that 3D is more useful than 2D (C08: untested).

---

## How the reviewer checks this
1. Read every changed user-facing string, export field and doc paragraph against N1 to N11.
2. Run the copy check (`tests/test_copy_rules`, added in Area B's first pull request), which scans UI strings and export templates for the banned terms above. A hit is either fixed or justified in the PR, for example the word "error" in a developer-facing log that the user never sees.
3. Load the fixture with a hidden limb, a fixture with two people and a fixture that fails to decode, and confirm the failures are visible.

Changing this list needs the user's approval in a pull request of its own.
