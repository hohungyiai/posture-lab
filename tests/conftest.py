from __future__ import annotations

import importlib.util
from collections.abc import Callable, Iterator
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from backend import db as db_module
from backend.db import Base

# Area B's sessions table is the target of recordings.session_id. Until Area B's
# package lands, tests use a minimal stand-in table with the same name and key.
try:
    HAVE_RECORDS = importlib.util.find_spec("backend.records.sessions") is not None
except ModuleNotFoundError:
    HAVE_RECORDS = False
if not HAVE_RECORDS and "sessions" not in Base.metadata.tables:

    class _StubSession(Base):
        __tablename__ = "sessions"
        id: Mapped[str] = mapped_column(String, primary_key=True)


def make_video(
    path: Path,
    frames: int = 8,
    size: tuple[int, int] = (160, 120),
    codec: str = "mpeg4",
    rate: int = 25,
    metadata: dict[str, str] | None = None,
) -> Path:
    """Write a synthetic test-pattern clip made for the tests (no people, no footage)."""
    with av.open(str(path), mode="w") as out:
        for k, v in (metadata or {}).items():
            out.metadata[k] = v
        stream = out.add_stream(codec, rate=rate)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        stream.time_base = Fraction(1, rate)
        for i in range(frames):
            img = np.zeros((size[1], size[0], 3), dtype=np.uint8)
            img[:, : (i + 1) * size[0] // frames] = (40 * (i % 6), 120, 200)
            frame = av.VideoFrame.from_ndarray(img, format="rgb24")
            frame.pts = i
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return path


@pytest.fixture
def env(tmp_path, monkeypatch) -> Iterator[Path]:
    data_dir = tmp_path / "data"
    monkeypatch.setenv("POSTURE_LAB_DATA_DIR", str(data_dir))
    monkeypatch.setenv("POSTURE_LAB_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.delenv("POSTURE_LAB_DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTURE_LAB_USER", "coach-test")
    db_module.get_engine.cache_clear()
    db_module.get_sessionmaker.cache_clear()
    yield data_dir
    db_module.get_engine().dispose()
    db_module.get_engine.cache_clear()
    db_module.get_sessionmaker.cache_clear()


class GateStub:
    """Stands in for Area B's consent rules. Records each call; can be told to block."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.blocked: dict[str, str] = {}

    def __call__(self, db, session_id: str, scope: str) -> None:
        self.calls.append((session_id, scope))
        if scope in self.blocked:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "consent_scope_missing",
                    "message": f"Consent scope '{scope}' is not ticked.",
                    "missing_scope": scope,
                    "reason": self.blocked[scope],
                },
            )


@pytest.fixture
def gate() -> GateStub:
    return GateStub()


@pytest.fixture
def client(env, gate) -> Iterator[TestClient]:
    from backend.main import create_app
    from backend.media.consent import get_consent_gate

    app = create_app()
    app.dependency_overrides[get_consent_gate] = lambda: gate
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session_id(client) -> str:
    """A session row for recordings to point at."""
    sid = "ses_test"
    with db_module.get_sessionmaker()() as db:
        if HAVE_RECORDS:
            from backend.records.models import Participant, RecordingSession

            db.add(Participant(id="par_test", pseudonym="P-test", created_by="coach-test"))
            db.flush()
            db.add(
                RecordingSession(
                    id=sid, participant_id="par_test", date_source="unknown", created_by="coach-test"
                )
            )
        else:
            db.add(_StubSession(id=sid))  # type: ignore[name-defined]  # noqa: F821
        db.commit()
    return sid


@pytest.fixture
def video(tmp_path) -> Callable[..., Path]:
    def _make(name: str = "clip.mp4", **kw) -> Path:
        return make_video(tmp_path / name, **kw)

    return _make
