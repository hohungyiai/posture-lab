"""Posture Lab API entry point.

Area A owns this file. Routers from each area are mounted here under /api.
Area B's router (backend.records.api.router) is mounted when that package exists.
"""

from __future__ import annotations

import importlib
import logging

from fastapi import FastAPI

from backend import __version__

log = logging.getLogger(__name__)

# Routers mounted under /api, as "module:attribute". Missing modules are skipped
# so each area can land its package in its own pull request.
ROUTERS = [
    "backend.records.api:router",
    "backend.media.api:router",
    "backend.pose.api:router",
]


def create_app() -> FastAPI:
    app = FastAPI(title="Posture Lab", version=__version__)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        # Reports that the API process is running. Says nothing about any recording.
        return {"status": "running", "version": __version__}

    for spec in ROUTERS:
        module_name, attr = spec.split(":")
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            if exc.name and module_name.startswith(exc.name):
                log.info("Router %s not present yet; skipped", spec)
                continue
            raise
        app.include_router(getattr(module, attr), prefix="/api")

    return app


app = create_app()
