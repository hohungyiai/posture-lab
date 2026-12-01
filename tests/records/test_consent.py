"""Spec stage 1: checks 1.1 to 1.7."""
import re
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from backend.records import consent, copy, levels
from backend.records.models import ConsentRecord, Participant, WithdrawalCode

from .conftest import give_consent, make_participant

ROOT = Path(__file__).resolve().parents[2]


# 1.1
def test_participant_needs_only_a_pseudonymous_id(client):
    p = make_participant(client, "ATH-01")
    assert p["pseudonym"] == "ATH-01"
    auto = make_participant(client)
    assert auto["pseudonym"].startswith("P-")


def test_participant_has_no_identifying_fields():
    columns = set(Participant.__table__.columns.keys())
    for banned in ("name", "first_name", "last_name", "dob", "date_of_birth", "email", "phone", "address"):
        assert banned not in columns


def test_participant_create_refuses_identifying_fields(client):
    r = client.post("/api/participants", json={"pseudonym": "X", "name": "Someone"})
    assert r.status_code == 422


def test_duplicate_pseudonym_refused(client):
    make_participant(client, "ATH-01")
    r = client.post("/api/participants", json={"pseudonym": "ATH-01"})
    assert r.status_code == 409


# 1.2
@pytest.mark.parametrize("answer", ["no", "unsure"])
def test_consent_blocked_unless_attested_adult(client, db, answer):
    p = make_participant(client)
    r = give_consent(client, p["id"], adult=answer)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["reason"] == "not_adult"
    assert "18 or over" in detail["message"]
    assert db.query(ConsentRecord).count() == 0
    after = client.get(f"/api/participants/{p['id']}").json()
    assert after["adult_attested"] == answer
    assert all(not v["allowed"] for v in after["permissions"].values())
    assert "18 or over" in after["consent_status"]


def test_later_no_answer_blocks_existing_consent(client):
    p = make_participant(client)
    assert give_consent(client, p["id"]).status_code == 201
    assert give_consent(client, p["id"], adult="unsure").status_code == 422
    perms = client.get(f"/api/participants/{p['id']}").json()["permissions"]
    assert not perms["process"]["allowed"]


def test_database_refuses_consent_without_adult(db):
    p = Participant(pseudonym="Z", created_by="t")
    code = WithdrawalCode(participant_id="x", code_hash="h", created_by="t")
    db.add_all([p])
    db.flush()
    code.participant_id = p.id
    db.add(code)
    db.flush()
    db.add(ConsentRecord(participant_id=p.id, version=1, asserted_by="t", scope_record=True,
                         scope_process=True, scope_retain=True, scope_export=True,
                         adult_attested="unsure", withdrawal_code_id=code.id, created_by="t"))
    with pytest.raises(IntegrityError):
        db.flush()


# 1.3
@pytest.mark.parametrize("missing", ["record", "process", "retain", "export"])
def test_each_scope_is_separate_and_named_when_missing(client, db, missing):
    p = make_participant(client)
    assert give_consent(client, p["id"], **{missing: False}).status_code == 201
    perms = client.get(f"/api/participants/{p['id']}").json()["permissions"]
    for scope, state in perms.items():
        assert state["allowed"] is (scope != missing)
    with pytest.raises(consent.ConsentBlocked) as exc:
        consent.require_scope(db, p["id"], missing)
    assert exc.value.missing_scope == missing
    assert f'"{missing}"' in exc.value.message


def test_all_scopes_must_be_answered(client):
    p = make_participant(client)
    r = client.post(f"/api/participants/{p['id']}/consent", json={"adult_attested": "yes", "record": True})
    assert r.status_code == 422


# 1.4
def test_status_wording_is_never_consented(client):
    p = make_participant(client)
    give_consent(client, p["id"])
    body = client.get(f"/api/participants/{p['id']}").json()
    assert body["consent_status"] == "Asserted by coach, not yet confirmed by athlete"
    assert not re.search(r"\bconsented\b", body["consent_status"], re.I)


def test_status_text_never_says_consented_in_any_state():
    for name in dir(copy):
        value = getattr(copy, name)
        if name.startswith("CONSENT_STATUS") and isinstance(value, str):
            assert not re.search(r"\bconsented\b", value, re.I), name


# 1.5
def test_no_consent_blocks_everything(client, db):
    p = make_participant(client)
    for scope in ("record", "process", "retain", "export"):
        with pytest.raises(consent.ConsentBlocked):
            consent.require_scope(db, p["id"], scope)


def test_record_only_allows_storing_but_not_processing(client, db):
    p = make_participant(client)
    give_consent(client, p["id"], record=True, process=False, retain=False, export=False)
    consent.require_scope(db, p["id"], "record")
    with pytest.raises(consent.ConsentBlocked) as exc:
        consent.require_scope(db, p["id"], "process")
    assert exc.value.reason == "scope_not_ticked"


# 1.6
def test_saving_consent_issues_code_and_notice(client, db):
    p = make_participant(client, "ATH-07")
    r = give_consent(client, p["id"], export=False, basis_note="signed club form held offline")
    assert r.status_code == 201
    body = r.json()
    code = body["withdrawal_code"]
    assert re.fullmatch(r"[A-Z2-9]{4}(-[A-Z2-9]{4}){3}", code)
    notice = body["notice"]
    assert code in notice
    assert "ATH-07" in notice
    assert "You have not confirmed it yourself" in notice
    assert "signed club form held offline" in notice
    assert "[ ] export the session record (not agreed)" in notice
    # Only the hash is stored.
    assert db.query(WithdrawalCode).filter_by(code_hash=code).count() == 0
    assert db.query(WithdrawalCode).filter_by(code_hash=consent.hash_code(code)).count() == 1


def test_resaving_consent_adds_a_version_and_keeps_old_codes(client, db):
    p = make_participant(client)
    first = give_consent(client, p["id"]).json()["withdrawal_code"]
    second = give_consent(client, p["id"], export=False).json()["withdrawal_code"]
    assert first != second
    history = client.get(f"/api/participants/{p['id']}/consent/history").json()
    assert [h["version"] for h in history] == [1, 2]
    assert history[0]["scopes"]["export"] is True  # earlier version unchanged
    assert consent.find_participant_by_code(db, first).id == p["id"]
    assert consent.find_participant_by_code(db, second.lower()).id == p["id"]


def test_withdrawal_page_address_is_printed_when_set(client):
    client.put("/api/settings/withdrawal_page_url", json={"value": "http://club-laptop.local/withdraw"})
    p = make_participant(client)
    assert "http://club-laptop.local/withdraw" in give_consent(client, p["id"]).json()["notice"]


# 1.7
def test_request_cannot_set_athlete_confirmed(client):
    p = make_participant(client)
    r = client.post(
        f"/api/participants/{p['id']}/consent",
        json={"adult_attested": "yes", "record": True, "process": True, "retain": True,
              "export": True, "athlete_confirmed": True},
    )
    assert r.status_code == 422


def test_database_refuses_athlete_confirmed(client, db):
    p = make_participant(client)
    give_consent(client, p["id"])
    rec = db.query(ConsentRecord).one()
    rec.athlete_confirmed = True
    with pytest.raises(IntegrityError):
        db.commit()


def test_no_code_path_sets_athlete_confirmed_true():
    pattern = re.compile(r"athlete_confirmed\s*(=|:)\s*True|athlete_confirmed\s*=\s*1\b|\"athlete_confirmed\"\s*:\s*true")
    hits = []
    for path in (ROOT / "backend").rglob("*.py"):
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{path}:{n}")
    assert hits == []


@pytest.mark.parametrize("aim", ["basic", "enhanced", "research"])
@pytest.mark.parametrize("evidence", list(levels.LADDER))
def test_research_and_enhanced_never_reached(aim, evidence):
    out = levels.cap_level(aim, evidence)
    assert out.reached in {"basic", "stored_only"}
    if aim != "basic":
        assert out.reason


def test_basis_is_always_coach_asserted(client):
    p = make_participant(client)
    rec = give_consent(client, p["id"]).json()["participant"]["consent"]
    assert rec["basis"] == "coach_asserted"
    assert rec["athlete_confirmed"] is False
