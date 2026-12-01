from fastapi.testclient import TestClient

from backend.main import create_app


def test_health_reports_running_only():
    client = TestClient(create_app())
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "running"


def test_app_starts_without_area_routers():
    # Area routers land in later pull requests; the app must start without them.
    create_app()
