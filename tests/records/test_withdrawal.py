"""Cross-cutting W.1 and W.2."""
import pytest

from backend.records import consent, withdrawal
from backend.records.models import (
    AuditEvent,
    ConsentRecord,
    Participant,
    RecordingSession,
    WithdrawalCode,
    WithdrawalLog,
)

from .conftest import give_consent, make_participant, make_session


def setup_athlete(client):
    p = make_participant(client, "ATH-09")
    code = give_consent(client, p["id"]).json()["withdrawal_code"]
    s = make_session(client, p["id"])
    return p, code, s


# W.1
def test_withdrawal_works_without_coach_identity(client):
    """The withdraw route takes no user dependency: only the code."""
    from backend.records.api import withdraw

    import inspect

    assert set(inspect.signature(withdraw).parameters) == {"body", "db"}


def test_withdrawal_deletes_everything_and_keeps_anonymous_log(client, db):
    p, code, s = setup_athlete(client)
    calls = []
    withdrawal.register_handler(lambda _db, pid, sids: calls.append((pid, sids)))

    r = client.post("/api/withdraw", json={"code": code.lower().replace("-", " ")})
    assert r.status_code == 200
    assert r.json()["deleted"] is True
    assert calls == [(p["id"], [s["id"]])]

    db.expire_all()
    assert db.get(Participant, p["id"]) is None
    assert db.query(ConsentRecord).count() == 0
    assert db.query(RecordingSession).count() == 0
    assert db.query(WithdrawalCode).count() == 0
    assert db.query(AuditEvent).filter_by(participant_id=p["id"]).count() == 0
    entry = db.query(WithdrawalLog).one()
    assert entry.outcome == "deleted"
    assert entry.deletion_completed_at is not None
    # Non-identifying: nothing in the log row mentions the participant.
    row_text = " ".join(str(getattr(entry, c)) for c in WithdrawalLog.__table__.columns.keys())
    for value in (p["id"], p["pseudonym"], s["id"], code):
        assert value not in row_text


def test_consent_is_blocked_before_handlers_run(client, SessionLocal):
    p, code, _ = setup_athlete(client)
    seen = {}

    def handler(_db, pid, _sids):
        other = SessionLocal()
        try:
            for scope in ("record", "process", "export"):
                with pytest.raises(consent.ConsentBlocked) as exc:
                    consent.require_scope(other, pid, scope)
                seen[scope] = exc.value.reason
        finally:
            other.close()

    withdrawal.register_handler(handler)
    client.post("/api/withdraw", json={"code": code})
    assert seen == {"record": "withdrawn", "process": "withdrawn", "export": "withdrawn"}


def test_handler_failure_leaves_withdrawn_and_pending(client, db):
    p, code, _ = setup_athlete(client)
    attempts = {"n": 0}

    def flaky(_db, _pid, _sids):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise OSError("disk busy")

    withdrawal.register_handler(flaky)
    r = client.post("/api/withdraw", json={"code": code})
    assert r.json()["deleted"] is False
    db.expire_all()
    part = db.get(Participant, p["id"])
    assert part.deletion_pending
    assert consent.latest_consent(part).status == "withdrawn"
    with pytest.raises(consent.ConsentBlocked):
        consent.require_scope(db, p["id"], "process")
    home = client.get("/api/home").json()
    assert any(f["kind"] == "deletion_pending" for f in home["retention"]["flags"])
    # Earlier consent version is untouched.
    assert [c.status for c in part.consents] == ["active", "withdrawn"]
    # Session creation and consent re-assertion are refused while pending.
    assert client.post("/api/sessions", json={"participant_id": p["id"], "date_source": "unknown"}).status_code == 409
    assert give_consent(client, p["id"]).status_code == 409

    assert client.post("/api/withdrawals/retry-pending").json() == {"completed": 1}
    db.expire_all()
    assert db.get(Participant, p["id"]) is None
    assert db.query(WithdrawalLog).one().outcome == "deleted"


def test_unknown_code(client):
    r = client.post("/api/withdraw", json={"code": "AAAA-BBBB-CCCC-DDDD"})
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "code_not_recognised"


def test_code_stops_working_after_deletion(client):
    _, code, _ = setup_athlete(client)
    assert client.post("/api/withdraw", json={"code": code}).status_code == 200
    assert client.post("/api/withdraw", json={"code": code}).status_code == 404


def test_other_participants_untouched(client, db):
    _, code, _ = setup_athlete(client)
    other = make_participant(client, "ATH-10")
    give_consent(client, other["id"])
    client.post("/api/withdraw", json={"code": code})
    consent.require_scope(db, other["id"], "process")


def test_failure_in_area_b_deletion_leaves_pending_not_a_crash(client, db, engine):
    """A row that still references the session (here a stand-in for Area A's
    recordings table) makes Area B's own delete fail: the athlete gets the
    pending message, not a server crash, and the gate stays closed."""
    p, code, s = setup_athlete(client)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE stub_recordings (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id))"
        )
        conn.exec_driver_sql("INSERT INTO stub_recordings VALUES ('r1', ?)", (s["id"],))
    r = client.post("/api/withdraw", json={"code": code})
    assert r.status_code == 200
    assert r.json()["deleted"] is False
    db.expire_all()
    assert db.get(Participant, p["id"]).deletion_pending
    with pytest.raises(consent.ConsentBlocked):
        consent.require_scope(db, p["id"], "record")
