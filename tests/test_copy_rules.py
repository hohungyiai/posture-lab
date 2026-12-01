"""The copy check named in docs/spec/NEVER_CLAIM.md ("How the reviewer checks this")."""
import pytest

from tests.copy_rules import check_text, scan


def test_no_banned_terms_in_user_facing_strings():
    hits = scan()
    report = "\n".join(f"{h.where}  [{h.rule}: {h.term}]  {h.text!r}" for h in hits)
    assert not hits, "Banned wording found (see docs/spec/NEVER_CLAIM.md):\n" + report


# The checker itself must catch what NEVER_CLAIM.md lists.
@pytest.mark.parametrize(
    "text",
    [
        "Posture score: 7/10",
        "Good posture",
        "Your stance could be optimised",
        "Accurate to 4.5°",
        "Error of 2.2 mm",
        "Detects subtle sway",
        "Deviation from ideal",
        "Measured 3D position",
        "Model confidence 92%",
        "Injury risk is low",
        "Athlete consented",
        "The first PDPA-compliant tool",
        "This is a novel approach",
        "Centre of pressure shifted",
        "Within 3 px of the true joint",
        "Landmarks found in 97% of frames are reliable",
    ],
)
def test_checker_catches_banned_wording(text):
    assert check_text("example", text), text


@pytest.mark.parametrize(
    "text",
    [
        "Asserted by coach, not yet confirmed by athlete",
        "Estimated 3D, not a measurement",
        "raw model score (visibility)",
        "Basic descriptive record, not a validated measurement",
        "Upload received",
        "Download the notice",
        "Correction saved as a new version",
        "x_px",
        "An engineering default, not a validated threshold",
        "2D landmarks in pixels of the original frame",
    ],
)
def test_checker_allows_required_wording(text):
    assert not check_text("example", text), text
