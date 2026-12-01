"""Cross-cutting W.3."""
from datetime import timedelta

from backend.records import retention, settings
from backend.records.models import RecordingSession
from backend.records.timeutil import utcnow

from .conftest import give_consent, make_participant, make_session


def test_retention_has_no_default(client):
    assert client.get("/api/settings").json()["retention_days"] is None
    home = client.get("/api/home").json()
    assert home["retention"]["retention_days"] is None
    assert "no built-in default" in home["retention"]["retention_message"].lower()


def test_retention_setting_validation(client):
    assert client.put("/api/settings/retention_days", json={"value": "0"}).status_code == 422
    assert client.put("/api/settings/retention_days", json={"value": "abc"}).status_code == 422
    assert client.put("/api/settings/retention_days", json={"value": "30"}).status_code == 200
    assert client.put("/api/settings/unknown_key", json={"value": "1"}).status_code == 404


def test_records_past_retention_are_flagged(client, db):
    p = make_participant(client)
    give_consent(client, p["id"])
    old = make_session(client, p["id"])
    fresh = make_session(client, p["id"])
    db.get(RecordingSession, old["id"]).created_at = utcnow() - timedelta(days=40)
    db.commit()
    settings.put(db, "retention_days", "30", "coach-test")
    flagged = {f.get("session_id") for f in retention.flags(db)["flags"] if f["kind"] == "past_retention"}
    assert flagged == {old["id"]}
    assert fresh["id"] not in flagged


def test_missing_retain_scope_is_flagged(client):
    p = make_participant(client)
    give_consent(client, p["id"], retain=False)
    make_session(client, p["id"])
    flags = client.get("/api/home").json()["retention"]["flags"]
    assert any(f["kind"] == "retain_not_covered" and f["participant_id"] == p["id"] for f in flags)
