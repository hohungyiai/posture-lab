"""Serve the built frontend from the API, same origin, no dev server (Area B).

`backend/main.py` calls `mount_frontend(app)` at the end of `create_app()`, after
every /api router, so API routes always match first. Nothing is mounted when the
build is missing, which keeps API-only runs and the test suite unchanged.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from backend.records import copy


def frontend_dist() -> Path:
    """Where the built frontend lives. The Docker image sets the variable."""
    return Path(os.environ.get("POSTURE_LAB_FRONTEND_DIST", "frontend/dist")).resolve()


def mount_frontend(app: FastAPI, dist: Path | None = None) -> bool:
    """Serve files from `dist`, and index.html for client routes. Returns whether it mounted."""
    dist = (dist or frontend_dist()).resolve()
    index = dist / "index.html"
    if not index.is_file():
        return False

    @app.api_route(
        "/api",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def api_not_found(rest: str = ""):
        # Registered after the routers: only reached when no API route matched.
        # Unknown API paths stay JSON 404s and never fall through to the app shell.
        raise HTTPException(404, {"code": "not_found", "message": copy.API_PATH_NOT_FOUND})

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str):
        if full_path:
            candidate = (dist / full_path).resolve()
            # is_relative_to blocks "../" escapes out of the build folder.
            if candidate.is_relative_to(dist) and candidate.is_file():
                return FileResponse(candidate)
        # Client routes such as /withdraw and /athletes/{id} get the app shell.
        return FileResponse(index)

    return True
