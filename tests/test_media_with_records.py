"""Upload through the real consent rules and withdrawal path of Area B (1.3, 1.5, W.1, W.2).

These run only when Area B's backend.records package is present.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import HAVE_RECORDS

pytestmark = pytest.mark.skipif(not HAVE_RECORDS, reason="needs Area B's backend.records")

SCOPES = {"record": True, "process": True, "retain": True, "export": True}


@pytest.fixture
def real_client(env):
    from backend.main import create_app

    with TestClient(create_app()) as c:
        yield c


def _participant_and_session(c: TestClient) -> tuple[str, str]:
    pid = c.post("/api/participants", json={}).json()["id"]
    sid = c.post("/api/sessions", json={"participant_id": pid, "date_source": "unknown"}).json()["id"]
    return pid, sid


def _upload(c: TestClient, sid: str, path: Path):
    return c.post(
        f"/api/sessions/{sid}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    )


def test_upload_blocked_without_consent(real_client, video, env):
    _, sid = _participant_and_session(real_client)
    resp = _upload(real_client, sid, video())
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert detail["code"] == "consent_scope_missing"
    assert detail["reason"]
    assert not (env / "originals").exists() or not any((env / "originals").iterdir())


def test_upload_blocked_when_record_scope_not_ticked(real_client, video):
    pid, sid = _participant_and_session(real_client)
    real_client.post(
        f"/api/participants/{pid}/consent",
        json={"adult_attested": "yes", **SCOPES, "record": False},
    )
    detail = _upload(real_client, sid, video()).json()["detail"]
    assert detail["missing_scope"] == "record"


def test_unknown_session_is_404(real_client, video):
    assert _upload(real_client, "ses_missing", video()).status_code == 404


def test_upload_allowed_then_withdrawal_deletes_it(real_client, video, env):
    pid, sid = _participant_and_session(real_client)
    consent = real_client.post(
        f"/api/participants/{pid}/consent", json={"adult_attested": "yes", **SCOPES}
    ).json()
    entry = _upload(real_client, sid, video()).json()["recordings"][0]
    assert entry["upload"]["state"] == "received"
    rec_id = entry["recording_id"]
    assert real_client.get(f"/api/recordings/{rec_id}").status_code == 200

    real_client.post("/api/withdraw", json={"code": consent["withdrawal_code"]})

    assert real_client.get(f"/api/recordings/{rec_id}").status_code == 404
    originals = env / "originals"
    assert not originals.exists() or not any(originals.iterdir())


def test_withdrawal_with_pending_deletion_blocks_viewing(real_client, video):
    """W.1: if deletion fails part-way, the recording is still refused, not shown."""
    from backend.records import withdrawal

    pid, sid = _participant_and_session(real_client)
    consent = real_client.post(
        f"/api/participants/{pid}/consent", json={"adult_attested": "yes", **SCOPES}
    ).json()
    rec_id = _upload(real_client, sid, video()).json()["recordings"][0]["recording_id"]

    def failing_handler(db, participant_id, session_ids):
        raise OSError("disk unavailable")

    withdrawal.clear_handlers()
    withdrawal.register_handler(failing_handler)
    try:
        result = real_client.post("/api/withdraw", json={"code": consent["withdrawal_code"]})
        assert result.json()["deleted"] is False
        for url in (
            f"/api/recordings/{rec_id}",
            f"/api/recordings/{rec_id}/original",
            f"/api/sessions/{sid}/recordings",
        ):
            resp = real_client.get(url)
            assert resp.status_code == 403, url
            assert resp.json()["detail"]["reason"] == "withdrawn"
    finally:
        withdrawal.clear_handlers()
