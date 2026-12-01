"""Spec stage 2: checks 2.1 to 2.4, and the interface helper for Area A."""
import pytest
from sqlalchemy.exc import IntegrityError

from backend.records import sessions
from backend.records.models import RecordingSession

from .conftest import give_consent, make_participant, make_session


# 2.1
def test_session_stores_required_fields(client):
    p = make_participant(client)
    s = make_session(client, p["id"], session_date="2026-11-30", date_source="entered", notes="indoor")
    assert s["participant_id"] == p["id"]
    assert s["session_date"] == "2026-11-30"
    assert s["date_source"] == "entered"
    assert s["notes"] == "indoor"
    assert s["entry_route"] == "existing_footage"
    assert s["stated_aim"] == "basic"
    assert s["created_by"] == "coach-test"


# 2.2
def test_unknown_date_is_stored_as_unknown(client, db):
    p = make_participant(client)
    s = make_session(client, p["id"])
    assert s["session_date"] == "unknown"
    assert db.get(RecordingSession, s["id"]).session_date is None


def test_unknown_source_with_a_date_is_refused(client):
    p = make_participant(client)
    r = client.post("/api/sessions", json={"participant_id": p["id"], "date_source": "unknown", "session_date": "2026-11-30"})
    assert r.status_code == 422


@pytest.mark.parametrize("source", ["entered", "file_metadata"])
def test_known_source_needs_a_date(client, source):
    p = make_participant(client)
    r = client.post("/api/sessions", json={"participant_id": p["id"], "date_source": source})
    assert r.status_code == 422
    assert "unknown" in r.json()["detail"]["message"]


def test_database_refuses_date_filled_in_for_unknown(client, db):
    p = make_participant(client)
    s = make_session(client, p["id"])
    import datetime

    db.get(RecordingSession, s["id"]).session_date = datetime.date.today()
    with pytest.raises(IntegrityError):
        db.commit()


# 2.3
def test_only_existing_footage_is_offered(client):
    opts = client.get("/api/sessions/options").json()
    routes = {r["key"]: r for r in opts["entry_routes"]}
    assert routes["existing_footage"]["available"] is True
    assert routes["guided_capture"]["available"] is False
    assert "not available yet" in routes["guided_capture"]["message"]
    p = make_participant(client)
    r = client.post("/api/sessions", json={"participant_id": p["id"], "date_source": "unknown", "entry_route": "guided_capture"})
    assert r.status_code == 422


# 2.4 and 6.5
def test_aim_carries_its_explanation(client):
    opts = client.get("/api/sessions/options").json()
    assert "evidence check decides" in opts["aim_help"]
    p = make_participant(client)
    s = make_session(client, p["id"], stated_aim="research")
    assert s["stated_aim"] == "research"
    assert s["highest_level_possible"] == "basic"
    assert "Basic" in s["level_reason"]


def test_get_participant_id_for_area_a(client, db):
    p = make_participant(client)
    s = make_session(client, p["id"])
    assert sessions.get_participant_id(db, s["id"]) == p["id"]
    with pytest.raises(sessions.SessionNotFound):
        sessions.get_participant_id(db, "nope")


def test_session_creation_records_audit(client, db):
    from backend.records.models import AuditEvent

    p = make_participant(client)
    give_consent(client, p["id"])
    s = make_session(client, p["id"])
    assert db.query(AuditEvent).filter_by(entity_id=s["id"], action="session_created").count() == 1


def test_records_use_the_shared_current_user(SessionLocal, monkeypatch):
    """One coach shows up under one name across both areas (no override here)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.db import get_db
    from backend.records.api import router

    app = FastAPI()
    app.include_router(router, prefix="/api")

    def _db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    c = TestClient(app)
    monkeypatch.setenv("POSTURE_LAB_USER", "coach-a")
    assert c.post("/api/participants", json={}).json()["created_by"] == "coach-a"
    monkeypatch.delenv("POSTURE_LAB_USER")
    assert c.post("/api/participants", json={}).json()["created_by"] == "unknown"
