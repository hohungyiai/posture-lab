"""Posture Lab API entry point.

Area A owns this file. Routers from each area are mounted here under /api.
Area B's router (backend.records.api.router) is mounted when that package exists.
Run with: uvicorn --factory backend.main:create_app
"""

from __future__ import annotations

import importlib
import logging
import tempfile

from fastapi import FastAPI
from sqlalchemy.engine import Engine

from backend import __version__
from backend.config import get_settings
from backend.db import Base, get_engine

log = logging.getLogger(__name__)

# Routers mounted under /api, as "module:attribute". Missing modules are skipped
# so each area can land its package in its own pull request.
ROUTERS = [
    "backend.records.api:router",
    "backend.media.api:router",
    "backend.pose.api:router",
]


def init_db(engine: Engine) -> list[str]:
    """Create every table whose foreign keys can be resolved; return the ones skipped.

    Runs after the routers are imported, so both areas' tables are registered.
    A table that points at a table not yet present (for example recordings ->
    sessions before Area B's package lands) is skipped and logged, not guessed.
    """
    present = set(Base.metadata.tables)
    ready, skipped = [], []
    for table in Base.metadata.tables.values():
        targets = {fk.target_fullname.split(".")[0] for fk in table.foreign_keys}
        (ready if targets <= present else skipped).append(table)
    Base.metadata.create_all(engine, tables=ready)
    for table in skipped:
        log.warning("Table %s not created: a table it refers to is not present yet", table.name)
    return [t.name for t in skipped]


def create_app(*, create_tables: bool = True) -> FastAPI:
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

    if create_tables:
        init_db(get_engine())

    # Uploads are spooled by the web framework before our code sees them. Keep those
    # temporary files inside the data folder, not the system temp folder.
    spool = get_settings().data_dir / "tmp"
    spool.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(spool)
    # Export zips left by a download interrupted before a restart are stale.
    from backend.records.export import sweep_temp_zips

    sweep_temp_zips()

    from backend.media import withdrawal

    withdrawal.register()

    if create_tables:
        # Runs left "running" by a stopped server are marked failed; queued ones resume.
        from backend.pose.jobs import get_job_queue

        get_job_queue().recover()

    # Area B: serve the built frontend from the same origin, after every /api
    # router, and only when frontend/dist exists (POSTURE_LAB_FRONTEND_DIST).
    from backend.records.webapp import mount_frontend

    mount_frontend(app)
    return app

