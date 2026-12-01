"""Shared database setup (Base, engine, get_db).

Interim copy from Area B so its first pull request can run on its own.
Area A's skeleton owns this file; on a merge conflict, Area A's version wins
(docs/contracts/AREA_A_B_INTERFACE.md, point 1). Area B only relies on
`Base` and `get_db` from here.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("POSTURE_LAB_DB_URL", "sqlite:///./posture_lab.sqlite3")
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record):  # pragma: no cover - driver hook
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def configure(url: str | None = None) -> sessionmaker[Session]:
    global _engine, _SessionLocal
    _engine = make_engine(url)
    Base.metadata.create_all(_engine)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _SessionLocal


def get_db() -> Iterator[Session]:
    if _SessionLocal is None:
        configure()
    assert _SessionLocal is not None
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()
