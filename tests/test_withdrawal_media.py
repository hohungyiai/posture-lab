from pathlib import Path

from backend.db import get_sessionmaker
from backend.media.models import Recording
from backend.media.withdrawal import delete_session_media


def test_withdrawal_deletes_originals_and_rows_and_can_run_twice(client, session_id, video):
    path = video()
    rec_id = client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    ).json()["recordings"][0]["recording_id"]
    with get_sessionmaker()() as db:
        stored = Path(db.get(Recording, rec_id).original_path)
        assert stored.exists()
        assert delete_session_media(db, "participant-1", [session_id]) == 1
        assert delete_session_media(db, "participant-1", [session_id]) == 0
        assert db.get(Recording, rec_id) is None
    assert not stored.exists()
    assert not stored.parent.exists()
