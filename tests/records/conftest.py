import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db import Base, get_db
from backend.records import withdrawal
from backend.config import current_user
from backend.records.api import router


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(eng, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def SessionLocal(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def db(SessionLocal):
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client(SessionLocal):
    app = FastAPI()
    app.include_router(router, prefix="/api")

    def _db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[current_user] = lambda: "coach-test"
    withdrawal.clear_handlers()
    with TestClient(app) as c:
        yield c
    withdrawal.clear_handlers()


ALL_SCOPES = {"record": True, "process": True, "retain": True, "export": True}


def make_participant(client, pseudonym=None):
    r = client.post("/api/participants", json={"pseudonym": pseudonym} if pseudonym else {})
    assert r.status_code == 201, r.text
    return r.json()


def give_consent(client, pid, adult="yes", **scopes):
    body = {"adult_attested": adult, **ALL_SCOPES, **scopes}
    return client.post(f"/api/participants/{pid}/consent", json=body)


def make_session(client, pid, **kw):
    body = {"participant_id": pid, "date_source": "unknown", **kw}
    r = client.post("/api/sessions", json=body)
    assert r.status_code == 201, r.text
    return r.json()
