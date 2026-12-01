"""Upload is gated on the "record" consent scope (1.3, 1.5)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from backend.media.consent import consent_blocked_detail, records_gate
from tests.conftest import HAVE_RECORDS


def test_upload_checks_record_scope(client, session_id, gate, video):
    path = video()
    client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    )
    assert gate.calls == [(session_id, "record")]


def test_blocked_upload_returns_403_with_reason_and_stores_nothing(
    client, session_id, gate, video, env
):
    gate.blocked["record"] = "withdrawn"
    path = video()
    resp = client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    )
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert detail["code"] == "consent_scope_missing"
    assert detail["missing_scope"] == "record"
    assert detail["reason"] == "withdrawn"
    assert not (env / "originals").exists()


def test_consent_blocked_detail_passes_reason_through():
    class Blocked(Exception):
        missing_scope = "process"
        message = "Processing is not covered."
        reason = "scope_not_ticked"

    assert consent_blocked_detail(Blocked()) == {
        "code": "consent_scope_missing",
        "message": "Processing is not covered.",
        "missing_scope": "process",
        "reason": "scope_not_ticked",
    }


@pytest.mark.skipif(HAVE_RECORDS, reason="Only meaningful before Area B's records exist")
def test_gate_fails_closed_without_consent_records():
    with pytest.raises(HTTPException) as exc:
        records_gate(None, "ses_any", "record")  # type: ignore[arg-type]
    assert exc.value.status_code == 503


@pytest.mark.parametrize("path", ["/api/recordings/{rec}", "/api/recordings/{rec}/original", "/api/sessions/{ses}/recordings"])
def test_reads_are_refused_when_record_scope_is_blocked(client, session_id, gate, video, path):
    """W.1: after withdrawal (or while its deletion is pending) nothing is viewable."""
    p = video()
    rec = client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (p.name, p.read_bytes(), "video/mp4"))],
    ).json()["recordings"][0]["recording_id"]
    url = path.format(rec=rec, ses=session_id)
    assert client.get(url).status_code == 200
    gate.blocked["record"] = "withdrawn"
    resp = client.get(url)
    assert resp.status_code == 403
    assert resp.json()["detail"]["reason"] == "withdrawn"
