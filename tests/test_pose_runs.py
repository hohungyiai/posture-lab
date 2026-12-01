"""Pose runs: 7.1 to 7.4, 8.3 / 8.4 data side, 12.1, and the 3D failure path (7.3, 12.4).

Uses a stand-in estimator that returns a fixed standing figure, so the run
logic is tested without footage of people. Frame brightness tells the stand-in
what to return: dark = nobody, mid = one person, bright = one person with the
left arm hidden.
"""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from pathlib import Path

import av
import jsonschema
import numpy as np
import pytest

from backend.db import get_sessionmaker
from backend.pose.estimator import RawLandmark, RawPose, RawWorldLandmark
from backend.pose.jobs import INTERRUPTED_REASON, JobQueue, get_job_queue
from backend.pose.landmarks import LANDMARK_NAMES, REGIONS
from backend.pose.runner import NO_3D_REASON
from backend.pose.runs import PoseRun
from scripts.make_example_pose_run import FIGURE
from tests.test_intake import StandInDetector

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "pose_run.schema.json").read_text())

NOBODY, PERSON, HIDDEN_ARM = 20, 100, 200
LEFT_ARM = {LANDMARK_NAMES[i] for i in REGIONS["left_arm"]}


def figure_video(path: Path, kinds: list[int], size=(160, 120)) -> Path:
    with av.open(str(path), mode="w") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        stream.time_base = Fraction(1, 10)
        for i, level in enumerate(kinds):
            frame = av.VideoFrame.from_ndarray(
                np.full((size[1], size[0], 3), level, dtype=np.uint8), format="rgb24"
            )
            frame.pts = i
            for p in stream.encode(frame):
                out.mux(p)
        for p in stream.encode():
            out.mux(p)
    return path


class StandInEstimator:
    name = "stand-in estimator (tests)"
    version = "test"
    model_file_sha256 = "0" * 64
    runtime_version = "test"

    def __init__(self, num_poses: int = 1, world: bool = True, fail_at: int | None = None,
                 fail_3d_at: int | None = None, x_shift: float = 0.0, on_frame=None,
                 second_person: float | None = None, script: list[list[float]] | None = None):
        self.parameters = {"num_poses": num_poses, "stand_in": True}
        self.world = world
        self.fail_at = fail_at
        self.fail_3d_at = fail_3d_at
        self.x_shift = x_shift
        self.on_frame = on_frame
        self.second_person = second_person
        self.script = script
        self.calls = 0
        self.closed = False

    def _pose(self, hidden_arm: bool, shift: float, frame_no: int) -> RawPose:
        lms, world = [], []
        for name in LANDMARK_NAMES:
            xn, yn, x3, y3, z3 = FIGURE[name]
            vis = 0.1 if hidden_arm and name in LEFT_ARM else 0.95
            lms.append(RawLandmark(xn + shift, yn, 0.0, vis, 0.98))
            world.append(RawWorldLandmark(x3, y3, z3))
        if not self.world:
            return RawPose(lms, None)
        if self.fail_3d_at is not None and frame_no >= self.fail_3d_at:
            return RawPose(lms, [ExplodingWorld()] * len(world))
        return RawPose(lms, world)

    def estimate(self, rgb, timestamp_ms):
        n = self.calls
        self.calls += 1
        if self.on_frame:
            self.on_frame(n)
        if self.fail_at is not None and n == self.fail_at:
            raise RuntimeError("stand-in failure")
        if self.script is not None:
            # Each entry is the people on that frame, as x offsets from the figure.
            return [self._pose(False, shift, n) for shift in self.script[n]]
        level = float(rgb.mean())
        if level < 60:
            return []
        hidden = level > 150
        poses = [self._pose(hidden, self.x_shift, n)]
        if self.second_person is not None:
            poses.append(self._pose(hidden, self.second_person, n))
        return poses

    def close(self):
        self.closed = True


class ExplodingWorld:
    @property
    def x(self):
        raise RuntimeError("bad world landmark")

    y = z = 0.0


@pytest.fixture
def make_queue(client):
    def _make(**kw):
        q = JobQueue(get_sessionmaker, estimator_factory=lambda n: StandInEstimator(num_poses=n, **kw),
                     inline=True)
        client.app.dependency_overrides[get_job_queue] = lambda: q
        return q

    return _make


@pytest.fixture
def ready(client, session_id, tmp_path):
    """Upload a clip and run intake with the stand-in detector; returns the recording id."""
    from backend.pose.detector import get_people_detector

    client.app.dependency_overrides[get_people_detector] = lambda: PeopleFromBrightness()

    def _ready(kinds: list[int], name: str = "clip.mp4") -> str:
        path = figure_video(tmp_path / name, kinds)
        rec_id = client.post(
            f"/api/sessions/{session_id}/recordings",
            files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
        ).json()["recordings"][0]["recording_id"]
        client.post(f"/api/recordings/{rec_id}/intake")
        return rec_id

    return _ready


class PeopleFromBrightness(StandInDetector):
    def detect(self, rgb):
        from backend.pose.detector import PersonBox

        return [] if float(rgb.mean()) < 60 else [PersonBox(40, 10, 120, 110)]


def _pose_file(client, run_id):
    resp = client.get(f"/api/pose-runs/{run_id}/pose")
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_7_1_progress_counts_real_frames(client, ready, make_queue):
    seen = []

    def watch(n):
        with get_sessionmaker()() as db:
            run = db.query(PoseRun).one()
            seen.append(run.frames_done)

    make_queue(on_frame=watch)
    rec = ready([PERSON] * 12)
    run = client.post(f"/api/recordings/{rec}/process").json()
    progress = client.get(f"/api/recordings/{rec}/progress").json()
    assert progress["state"] == "complete"
    assert progress["frames_done"] == progress["frames_total"] == 12
    assert progress["frames_total_source"] == "decoded_count"
    # Progress was written while frames were being processed, and only went up.
    assert seen == sorted(seen) and 0 < max(seen) < 12
    assert run["pose_run_id"] == progress["pose_run_id"]


def test_pose_file_matches_schema_and_marks_statuses(client, ready, make_queue):
    make_queue()
    rec = ready([PERSON, HIDDEN_ARM, NOBODY, PERSON])
    run_id = client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"]
    doc = _pose_file(client, run_id)
    jsonschema.validate(doc, SCHEMA)
    assert doc["is_example"] is False
    f0, f1, f2, _ = doc["frames"]
    assert set(f0["region_status"].values()) == {"seen"}
    # 8.3 / 8.4: a hidden arm is inferred, never seen.
    assert f1["region_status"]["left_arm"] == "inferred"
    assert all(
        lm["status"] == "inferred" for lm in f1["landmarks_2d"] if LANDMARK_NAMES[lm["index"]] in LEFT_ARM
    )
    # No person: no landmarks at all, every region unavailable.
    assert f2["subject_detected"] == "no"
    assert f2["landmarks_2d"] is None and f2["landmarks_3d_estimated"] is None
    assert set(f2["region_status"].values()) == {"unavailable"}
    # 2D in pixels of the original frame (12.4).
    nose = f0["landmarks_2d"][0]
    assert nose["x_px"] == pytest.approx(FIGURE["nose"][0] * 160, abs=0.01)
    assert doc["coordinate_frames"]["landmarks_3d_estimated"]["validated"] is False


def test_7_2_failure_is_reported_and_original_kept(client, ready, make_queue, session_id):
    make_queue(fail_at=3)
    rec = ready([PERSON] * 8)
    before = client.get(f"/api/recordings/{rec}").json()["original"]["sha256"]
    run = client.post(f"/api/recordings/{rec}/process").json()
    assert run["state"] == "failed"
    assert run["failure_reason"] and "original is kept" in run["failure_reason"]
    assert run["stages"]["pose_2d"]["state"] == "failed"
    original = client.get(f"/api/recordings/{rec}/original").content
    assert hashlib.sha256(original).hexdigest() == before
    assert client.get(f"/api/pose-runs/{run['pose_run_id']}/pose").status_code == 409


def test_7_2_one_recording_failing_does_not_stop_another(client, ready, make_queue):
    make_queue(fail_at=0)
    bad = ready([PERSON] * 4, "bad.mp4")
    assert client.post(f"/api/recordings/{bad}/process").json()["state"] == "failed"
    make_queue()
    good = ready([PERSON] * 4, "good.mp4")
    assert client.post(f"/api/recordings/{good}/process").json()["state"] == "complete"


def test_7_3_no_world_landmarks_fails_3d_only(client, ready, make_queue):
    make_queue(world=False)
    rec = ready([PERSON] * 4)
    run = client.post(f"/api/recordings/{rec}/process").json()
    assert run["state"] == "complete"
    assert run["stages"]["pose_2d"]["state"] == "complete"
    assert run["stages"]["pose_3d_estimated"] == {"state": "failed", "reason": NO_3D_REASON}
    doc = _pose_file(client, run["pose_run_id"])
    jsonschema.validate(doc, SCHEMA)
    assert all(f["landmarks_3d_estimated"] is None for f in doc["frames"])
    assert all(f["landmarks_2d"] for f in doc["frames"])


def test_7_3_3d_error_part_way_keeps_2d_and_drops_all_3d(client, ready, make_queue):
    make_queue(fail_3d_at=2)
    rec = ready([PERSON] * 5)
    run = client.post(f"/api/recordings/{rec}/process").json()
    stage = run["stages"]["pose_3d_estimated"]
    assert stage["state"] == "failed"
    assert "Video and 2D are available" in stage["reason"]
    doc = _pose_file(client, run["pose_run_id"])
    jsonschema.validate(doc, SCHEMA)
    assert all(f["landmarks_3d_estimated"] is None for f in doc["frames"])
    assert all(f["landmarks_2d"] for f in doc["frames"])


def test_7_4_provenance_on_run_and_file(client, ready, make_queue):
    make_queue()
    rec = ready([PERSON] * 3)
    run = client.post(f"/api/recordings/{rec}/process").json()
    prov = run["provenance"]
    for key in ("model_name", "model_version", "model_file_sha256", "code_version", "parameters"):
        assert prov[key], key
    assert prov["code_version"] != ""
    doc = _pose_file(client, run["pose_run_id"])
    assert doc["provenance"] == prov
    assert doc["source"]["original_sha256"] == client.get(f"/api/recordings/{rec}").json()["original"]["sha256"]


def test_12_1_reprocessing_adds_a_run_and_keeps_the_earlier_file(client, ready, make_queue):
    make_queue()
    rec = ready([PERSON] * 3)
    first = client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"]
    second = client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"]
    assert first != second
    runs = client.get(f"/api/recordings/{rec}/pose-runs").json()["pose_runs"]
    assert [r["pose_run_id"] for r in runs] == [first, second]
    assert _pose_file(client, first)["pose_run_id"] == first


def test_processing_needs_intake_and_a_reviewable_level(client, session_id, video, ready, make_queue):
    make_queue()
    path = video()
    no_intake = client.post(
        f"/api/sessions/{session_id}/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    ).json()["recordings"][0]["recording_id"]
    assert client.post(f"/api/recordings/{no_intake}/process").json()["detail"]["code"] == "intake_needed"
    empty = ready([NOBODY] * 4, "empty.mp4")
    resp = client.post(f"/api/recordings/{empty}/process")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "not_reviewable"


def test_process_needs_process_scope_and_reads_need_record_scope(client, gate, ready, make_queue):
    make_queue()
    rec = ready([PERSON] * 3)
    run_id = client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"]
    gate.blocked["process"] = "scope_not_ticked"
    assert client.post(f"/api/recordings/{rec}/process").status_code == 403
    gate.blocked["record"] = "withdrawn"
    for url in (
        f"/api/recordings/{rec}/pose-runs",
        f"/api/recordings/{rec}/progress",
        f"/api/pose-runs/{run_id}",
        f"/api/pose-runs/{run_id}/pose",
    ):
        resp = client.get(url)
        assert resp.status_code == 403, url
        assert resp.json()["detail"]["reason"] == "withdrawn"


def test_coach_selected_subject_is_followed(client, ready, make_queue, tmp_path):
    """With two people, landmarks come from the person the coach picked (the one on the right)."""
    from backend.pose.detector import PersonBox, get_people_detector

    class TwoPeople:
        name = "two"

        def detect(self, rgb):
            # Boxes around the two stand-in figures: left one (shifted -0.3) and right one.
            return [PersonBox(8, 10, 56, 110), PersonBox(55, 10, 105, 110)]

    client.app.dependency_overrides[get_people_detector] = lambda: TwoPeople()
    make_queue(second_person=-0.3)  # a second person 0.3 of the frame to the left
    path = figure_video(tmp_path / "two.mp4", [PERSON] * 4)
    from tests.conftest import GateStub  # noqa: F401

    rec = client.post(
        "/api/sessions/ses_test/recordings",
        files=[("files", (path.name, path.read_bytes(), "video/mp4"))],
    ).json()["recordings"][0]["recording_id"]
    client.post(f"/api/recordings/{rec}/intake")
    assert client.post(f"/api/recordings/{rec}/process").status_code == 409  # pick first
    client.post(f"/api/recordings/{rec}/subject", json={"frame_index": 0, "person_index": 1})
    run = client.post(f"/api/recordings/{rec}/process").json()
    doc = _pose_file(client, run["pose_run_id"])
    assert doc["subject"]["selection"] == "coach_selected"
    nose_x = doc["frames"][0]["landmarks_2d"][0]["x_px"]
    assert nose_x == pytest.approx(FIGURE["nose"][0] * 160, abs=0.01)  # right-hand person, not shifted
    assert all(f["people_detected"] == 2 for f in doc["frames"])


def test_recover_marks_interrupted_runs_failed_and_resumes_queued(client, ready, make_queue):
    q = make_queue()
    rec = ready([PERSON] * 3)
    with get_sessionmaker()() as db:
        db.add(PoseRun(id="run_stuck", recording_id=rec, state="running", created_by="t"))
        db.add(PoseRun(id="run_waiting", recording_id=rec, state="queued", created_by="t"))
        db.commit()
    q.recover()
    assert client.get("/api/pose-runs/run_stuck").json()["failure_reason"] == INTERRUPTED_REASON
    assert client.get("/api/pose-runs/run_waiting").json()["state"] == "complete"


def test_background_worker_processes_runs(client, ready):
    q = JobQueue(get_sessionmaker, estimator_factory=lambda n: StandInEstimator(n))
    client.app.dependency_overrides[get_job_queue] = lambda: q
    rec = ready([PERSON] * 3)
    run = client.post(f"/api/recordings/{rec}/process").json()
    assert run["state"] in ("queued", "running", "complete")
    q.join()
    assert client.get(f"/api/pose-runs/{run['pose_run_id']}").json()["state"] == "complete"


def test_pose_file_is_read_only_and_withdrawal_deletes_it(client, ready, make_queue, session_id):
    from backend.media.withdrawal import delete_session_media

    make_queue()
    rec = ready([PERSON] * 3)
    run_id = client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"]
    with get_sessionmaker()() as db:
        path = Path(db.get(PoseRun, run_id).pose_path)
        assert path.exists() and not path.stat().st_mode & 0o222
        delete_session_media(db, "par", [session_id])
        assert db.get(PoseRun, run_id) is None
    assert not path.exists()
    assert not path.parent.exists()


# --- Subject following (review of #10) ---------------------------------------------

from backend.pose.runner import LOST_REASON, MAX_JUMP_PER_FRAME, associate, choose_seed  # noqa: E402

SUBJECT, BYSTANDER = 0.0, 0.35  # x offsets; the gap is far beyond the per-frame limit


def _scripted(client, ready, make_queue, script, kinds=None):
    make_queue(script=script)
    rec = ready(kinds or [PERSON] * len(script))
    run = client.post(f"/api/recordings/{rec}/process").json()
    doc = _pose_file(client, run["pose_run_id"])
    jsonschema.validate(doc, SCHEMA)
    return doc


def _nose_offsets(doc):
    return [
        None if f["landmarks_2d"] is None else round(f["landmarks_2d"][0]["x_px"] / 160 - FIGURE["nose"][0], 3)
        for f in doc["frames"]
    ]


def test_max_jump_is_recorded_as_an_engineering_default(client, ready, make_queue):
    doc = _scripted(client, ready, make_queue, [[SUBJECT]] * 3)
    params = doc["provenance"]["parameters"]
    assert params["max_jump_per_frame"] == MAX_JUMP_PER_FRAME
    assert "engineering rule, not validated" in params["subject_association"]


def test_subject_leaves_while_a_bystander_stays(client, ready, make_queue):
    """The bystander is never written as the subject, even when they are the only one in view."""
    script = [[SUBJECT, BYSTANDER], [SUBJECT, BYSTANDER], [BYSTANDER], [BYSTANDER], [BYSTANDER]]
    # Intake sees two people on some frames, so the coach must pick; pick the subject.
    from backend.pose.detector import PersonBox, get_people_detector

    class Two:
        name = "two"

        def detect(self, rgb):
            return [PersonBox(60, 10, 100, 110), PersonBox(116, 10, 156, 110)]

    client.app.dependency_overrides[get_people_detector] = lambda: Two()
    make_queue(script=script)
    rec = ready([PERSON] * 5, "leave.mp4")
    client.post(f"/api/recordings/{rec}/subject", json={"frame_index": 0, "person_index": 0})
    doc = _pose_file(client, client.post(f"/api/recordings/{rec}/process").json()["pose_run_id"])
    jsonschema.validate(doc, SCHEMA)
    assert _nose_offsets(doc) == [0.0, 0.0, None, None, None]
    for f in doc["frames"][2:]:
        assert f["subject_detected"] == "no"
        assert f["failure_reason"] == LOST_REASON
        assert set(f["region_status"].values()) == {"unavailable"}
        assert f["people_detected"] == 1  # the bystander is counted, not kept


def test_subject_leaves_then_comes_back(client, ready, make_queue):
    script = [[SUBJECT], [SUBJECT], [], [BYSTANDER], [SUBJECT], [SUBJECT]]
    doc = _scripted(client, ready, make_queue, script)
    assert _nose_offsets(doc) == [0.0, 0.0, None, None, 0.0, 0.0]
    assert doc["frames"][2]["failure_reason"] is None  # nobody in view
    assert doc["frames"][3]["failure_reason"] == LOST_REASON  # only a bystander in view


def test_following_starts_from_the_frame_the_coach_picked_on():
    """The coach picked person A on frame 3. Seeding that box at frame 0 instead would lock onto B."""
    a = [(0.1 + 0.1 * i, 0.5) for i in range(5)]  # A walks in from the left: 0.1 .. 0.5
    b = [(0.6, 0.5)] * 5  # B stands still at 0.6
    centres = [[a[i], b[i]] for i in range(5)]
    choice = {"frame_index": 3, "box_px": {"x0": 35, "x1": 45, "y0": 40, "y1": 60}}  # A at 0.4
    seed_frame, seed = choose_seed(centres, choice, 100, 100)
    assert seed_frame == 3 and seed == pytest.approx((0.4, 0.5))
    chosen, _ = associate(centres, seed_frame, seed, max_jump=0.12)
    assert chosen == [0, 0, 0, 0, 0]
    # The old behaviour (seed applied at frame 0, no jump limit) took B there:
    wrong, _ = associate(centres, 0, seed, max_jump=1.0)
    assert wrong[0] == 1


def test_more_than_one_person_with_no_pick_is_not_guessed():
    centres = [[(0.2, 0.5), (0.8, 0.5)]] * 3
    seed_frame, seed = choose_seed(centres, None, 100, 100)
    chosen, reasons = associate(centres, seed_frame, seed)
    assert chosen == [None, None, None]
    assert all(reasons)


def test_every_person_is_counted_even_when_intake_found_one(client, ready, make_queue):
    """The model is always asked for several poses, so a second person later in the clip is counted."""
    doc = _scripted(client, ready, make_queue, [[SUBJECT], [SUBJECT], [SUBJECT, BYSTANDER]])
    assert [f["people_detected"] for f in doc["frames"]] == [1, 1, 2]
    assert _nose_offsets(doc) == [0.0, 0.0, 0.0]
    assert doc["provenance"]["parameters"]["num_poses"] > 1
