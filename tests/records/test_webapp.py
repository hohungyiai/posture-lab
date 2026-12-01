"""Serving the built frontend from the API (no dev server in normal use)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.records.webapp import mount_frontend


@pytest.fixture
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><div id=root>SHELL</div>")
    (d / "assets" / "app.js").write_text("console.log('app')")
    (tmp_path / "secret.txt").write_text("outside the build")
    return d


@pytest.fixture
def client(dist):
    app = FastAPI()

    @app.get("/api/known")
    def known():
        return {"ok": True}

    @app.post("/api/post-only")
    def post_only():
        return {"ok": True}

    assert mount_frontend(app, dist) is True
    return TestClient(app)


def test_api_routes_still_answer(client):
    assert client.get("/api/known").json() == {"ok": True}
    assert client.post("/api/post-only").json() == {"ok": True}


@pytest.mark.parametrize("method", ["get", "post", "put", "delete"])
@pytest.mark.parametrize("path", ["/api/nope", "/api/participants/x/nope", "/api"])
def test_unknown_api_paths_are_json_404_never_the_app(client, method, path):
    r = getattr(client, method)(path)
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["detail"]["code"] == "not_found"
    assert "SHELL" not in r.text


def test_static_files_are_served(client):
    r = client.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log" in r.text


@pytest.mark.parametrize("path", ["/", "/withdraw", "/athletes/abc123", "/settings"])
def test_client_routes_get_the_app_shell(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "SHELL" in r.text


def test_no_escape_from_the_build_folder(client):
    for path in ["/../secret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt"]:
        r = client.get(path)
        assert "outside the build" not in r.text


def test_nothing_mounted_without_a_build(tmp_path):
    app = FastAPI()
    assert mount_frontend(app, tmp_path / "missing") is False
    assert TestClient(app).get("/withdraw").status_code == 404


def test_create_app_serves_frontend_after_api(dist, monkeypatch):
    from backend.main import create_app

    monkeypatch.setenv("POSTURE_LAB_FRONTEND_DIST", str(dist))
    c = TestClient(create_app(create_tables=False))
    assert c.get("/api/health").json()["status"] == "running"
    assert "SHELL" in c.get("/withdraw").text
    r = c.get("/api/definitely-not-a-route")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "not_found"


def test_create_app_without_build_is_api_only(tmp_path, monkeypatch):
    from backend.main import create_app

    monkeypatch.setenv("POSTURE_LAB_FRONTEND_DIST", str(tmp_path / "none"))
    c = TestClient(create_app(create_tables=False))
    assert c.get("/withdraw").status_code == 404
