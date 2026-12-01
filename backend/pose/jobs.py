"""One local background worker for pose runs, with the job table as its queue.

The coach can close the browser and come back: runs carry on in the API
process. At start-up, a run left "running" by a stopped server is marked failed
with a plain reason, and queued runs are picked up again.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.pose.estimator import mediapipe_estimator
from backend.pose.runner import EstimatorFactory, process_run
from backend.pose.runs import PoseRun

log = logging.getLogger(__name__)

INTERRUPTED_REASON = "Processing stopped because the server was restarted. Start it again."


class JobQueue:
    def __init__(
        self,
        sessions: Callable[[], sessionmaker[Session]],
        estimator_factory: EstimatorFactory = mediapipe_estimator,
        inline: bool = False,
    ):
        self._sessions = sessions
        self._factory = estimator_factory
        self._inline = inline
        self._queue: queue.Queue[str] = queue.Queue()
        self._thread: threading.Thread | None = None

    def submit(self, run_id: str) -> None:
        if self._inline:
            process_run(self._sessions(), run_id, self._factory)
            return
        self._ensure_worker()
        self._queue.put(run_id)

    def recover(self) -> None:
        with self._sessions()() as db:
            for run in db.scalars(select(PoseRun).where(PoseRun.state == "running")):
                run.state = "failed"
                run.failure_reason = INTERRUPTED_REASON
                run.finished_at = datetime.now(UTC)
            queued = [r.id for r in db.scalars(select(PoseRun).where(PoseRun.state == "queued"))]
            db.commit()
        for run_id in queued:
            self.submit(run_id)

    def _ensure_worker(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, name="pose-worker", daemon=True)
            self._thread.start()

    def _work(self) -> None:
        while True:
            run_id = self._queue.get()
            try:
                process_run(self._sessions(), run_id, self._factory)
            except Exception:  # never let one run kill the worker
                log.exception("Pose worker error on %s", run_id)
            finally:
                self._queue.task_done()

    def join(self) -> None:
        self._queue.join()


_queue: JobQueue | None = None
_queue_lock = threading.Lock()


def get_job_queue() -> JobQueue:
    """FastAPI dependency. Tests override it with an inline queue and a stand-in estimator."""
    global _queue
    with _queue_lock:
        if _queue is None:
            from backend.db import get_sessionmaker

            _queue = JobQueue(get_sessionmaker)
        return _queue
