from fastapi.testclient import TestClient

from backend.main import create_app


def test_health_reports_running_only():
    client = TestClient(create_app(create_tables=False))
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "running"


def test_app_starts_without_area_routers():
    # Area routers land in later pull requests; the app must start without them.
    create_app(create_tables=False)


def test_current_user_reads_posture_lab_user(monkeypatch):
    from backend.config import current_user

    monkeypatch.setenv("POSTURE_LAB_USER", "coach-a")
    assert current_user() == "coach-a"
    monkeypatch.delenv("POSTURE_LAB_USER")
    assert current_user() == "unknown"


def test_startup_creates_tables(env):
    from sqlalchemy import inspect

    from backend.db import get_engine
    from backend.main import create_app

    create_app()
    assert "recordings" in inspect(get_engine()).get_table_names()
