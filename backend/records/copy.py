"""Every user-facing sentence Area B's backend returns.

Kept in one place so tests/test_copy_rules.py can check them against
docs/spec/NEVER_CLAIM.md.
"""

CONSENT_STATUS_ACTIVE = "Asserted by coach, not yet confirmed by athlete"
CONSENT_STATUS_NONE = "No consent asserted yet"
CONSENT_STATUS_WITHDRAWN = "Withdrawn by athlete"
CONSENT_STATUS_DELETION_PENDING = "Withdrawn by athlete. Deletion of their data has not finished."
CONSENT_STATUS_NOT_ADULT = (
    "Blocked: the athlete has not been confirmed as 18 or over, so coach-asserted consent "
    "cannot be saved"
)

ADULT_QUESTION = "Is the athlete 18 or over?"
ADULT_BLOCKED = (
    "Consent was not saved. Coach-asserted consent is only allowed for athletes confirmed as "
    "18 or over, and the answer given was \"{answer}\". The profile is kept, and processing "
    "stays blocked for this athlete."
)

SCOPE_LABELS = {
    "record": "store recordings",
    "process": "run pose tracking",
    "retain": "keep data after the session",
    "export": "export the session record",
}

BLOCK_NO_PARTICIPANT = "This athlete profile was not found."
BLOCK_WITHDRAWN = "The athlete has withdrawn. Nothing more can be stored, processed, reviewed or exported."
BLOCK_NOT_ADULT = (
    "Blocked: the athlete has not been confirmed as 18 or over, so coach-asserted consent "
    "does not cover this."
)
BLOCK_NO_CONSENT = "Blocked: no consent has been asserted for this athlete, so \"{scope}\" is not covered."
BLOCK_MISSING_SCOPE = (
    "Blocked: the consent asserted for this athlete does not include \"{scope}\" ({label})."
)

SESSION_DATE_REQUIRED = "A date is needed when the date source is \"{source}\". Choose \"unknown\" if the date is not known."
SESSION_DATE_NOT_ALLOWED = "The date source is \"unknown\", so no date is stored."
GUIDED_CAPTURE_UNAVAILABLE = "Guided capture is not available yet. Only existing footage can be used."
AIM_HELP = (
    "The aim is a goal. The evidence check decides which level each recording reaches."
)

LEVEL_REASON_ABOVE_BASIC = {
    "enhanced": (
        "Enhanced needs documented relationships between recordings. In this prototype "
        "every relationship is marked unknown, so the most a recording can reach is Basic."
    ),
    "research": (
        "Research needs independently checked spatial and timing references and the "
        "athlete's own consent. This prototype has neither, so the most a recording can "
        "reach is Basic."
    ),
}

API_PATH_NOT_FOUND = "There is no such address, or no such method for it, in the Posture Lab API."
UNKNOWN_SETTING = "There is no such setting."
SESSION_NOT_FOUND = "Session not found."
PSEUDONYM_TAKEN = "That pseudonymous ID is already in use."
CODE_NOT_RECOGNISED = (
    "That code was not recognised. Check it against your notice. If your data was already "
    "deleted, the code no longer works."
)
WITHDRAWAL_DONE = (
    "Your withdrawal is recorded. Your recordings, the data made from them and the coach's "
    "notes about them have been deleted. A record that a withdrawal happened, and when, is "
    "kept without your ID. If your coach downloaded any exports, they are asked to delete "
    "those copies and confirm it. The app cannot delete a file on their device itself."
)
WITHDRAWAL_PENDING = (
    "Your withdrawal is recorded and nothing more will be done with your data. Deleting it "
    "did not finish, and the coach's home screen now shows it as waiting to be deleted."
)

RETENTION_NOT_SET = (
    "No retention period is set. Choose one in settings. There is no built-in default."
)
RETENTION_PAST = "Stored longer than the retention period ({days} days) set in settings."
RETENTION_NO_RETAIN_SCOPE = (
    "The consent asserted for this athlete does not include keeping data after the session."
)
RETENTION_DAYS_INVALID = "Enter a whole number of days, 1 or more."
DELETION_PENDING_FLAG = "An athlete withdrew and deleting their data has not finished."

NOTICE_TEMPLATE = """\
Posture Lab: what is held about you and how to withdraw

Your coach has recorded consent on your behalf. You have not confirmed it yourself.

Your ID in Posture Lab: {pseudonym}
Recorded by: {asserted_by}, on {asserted_on}
Basis your coach gave: {basis_note}

Your coach says you agreed to the following:
{scope_lines}

What Posture Lab holds: video your coach uploads, 2D and estimated 3D skeletons
made from that video, and your coach's notes about it. Posture Lab only
describes visible posture.

How to withdraw, without asking your coach:
  1. Go to the withdrawal page: {withdrawal_page}
  2. Enter this code: {code}

Withdrawing stops all processing and deletes your recordings, the data made from
them and the notes about them. Copies your coach already exported are not
deleted by this.

Keep this notice. The code is shown only once.
"""
NOTICE_SCOPE_YES = "  [x] {label}"
NOTICE_SCOPE_NO = "  [ ] {label} (not agreed)"
NOTICE_BASIS_NONE = "none given"
NOTICE_PAGE_NOT_SET = "(the address has not been set; ask for it when you receive this notice)"

# Observations and landmark moves (stage 8)
POSE_RUN_NOT_FOUND = "This processing run was not found."
POSE_RUNS_UNAVAILABLE = "Pose processing is not part of this build, so there is nothing to review yet."
POSE_FILE_NOT_AVAILABLE = "This processing run has no pose file, so it cannot be reviewed."
FRAME_NOT_FOUND = "Frame {frame} is not in this processing run, which has frames {first} to {last}."
FRAME_RANGE_REVERSED = "The end frame comes before the start frame."
LANDMARK_NOT_FOUND = "There is no point number {index} in this pose file."
LANDMARK_NOT_DRAWN = (
    "This point is not drawn on this frame because the model could not place it, so there is "
    "nothing to move. Only drawn points can be moved."
)
POSITION_OUTSIDE_FRAME = "The new position is outside the frame."
NOTES_TOO_LONG = "Notes can be at most {limit} characters."
MOVE_CLASHED = "Someone else moved this point at the same moment. Look at the latest position and save again."

# Comparison (stage 10)
COMPARABILITY_NOT_ESTABLISHED = (
    "Comparability has not been established. Prototype 1 has no rules for when two "
    "observations can be compared, so no difference between them is calculated or shown."
)
COMPARISON_LIMITATIONS = (
    "Shown side by side only. The two observations are not aligned, overlaid or combined, "
    "and no numeric difference is given. Camera position and viewpoint are not known for "
    "either recording, so a difference in how a pose looks may come from the camera, not the athlete."
)
COMPARISON_SAME_OBSERVATION = "Choose two different observations."
COMPARISON_DIFFERENT_ATHLETES = "Both observations must belong to the same athlete."
OBSERVATION_NOT_FOUND = "This observation was not found."
COMPARISON_NOT_FOUND = "This comparison was not found."

# Export (stage 12)
EXPORT_HEADER = "Basic descriptive record. Not a validated measurement."
EXPORT_ORIGINAL_MISSING = (
    "The original video was chosen for export but its file could not be found, so it is not in this export. "
    "Nothing else about the recording was changed."
)
EXPORT_ORIGINALS_NOTE = (
    "Original videos are not included unless chosen separately, because they may show other people."
)
EXPORT_CONSENT_NOTE = "Consent was asserted by the coach and has not been confirmed by the athlete."
EXPORT_CORRECTIONS_NOTE = (
    "Points moved by the coach. A separate layer: the model's output in the pose files is unchanged."
)
EXPORT_3D_NOTE = "Estimated 3D from a single camera, in the model's own units. Not a measurement."
EXPORT_NO_POSE_FILE = "This processing run has no pose file, so none is included."

EXPORT_MISSING_VALUES = (
    'A value that could not be read or does not exist is either null or the string "unknown". '
    "Nothing is filled in or estimated."
)
EXPORT_EXAMPLE_NOTICE = "Example data, not a result. One or more pose files in this export are example data."
EXPORT_OTHER_SESSION = "This observation belongs to another session of the same athlete, so it is not in this export."

EXPORT_ON_WITHDRAWAL = (
    "If the athlete withdraws, this file must be deleted. The app will list it for deletion, "
    "but it cannot delete a downloaded copy itself."
)
COPIES_TO_DELETE = (
    "An athlete has withdrawn. Their records in the app are deleted, but these exports were "
    "downloaded earlier. Delete every copy, including any you sent on, then confirm here."
)
COPIES_CONFIRM_NOTE = (
    "Confirming records who confirmed and when. The app cannot check that the files are gone."
)
NOTHING_TO_CONFIRM = "There are no downloaded copies waiting to be confirmed for this withdrawal."
