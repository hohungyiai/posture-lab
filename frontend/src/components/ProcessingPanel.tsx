import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { pose, type PoseRun, type RecordingView } from "../api";
import { messageOf } from "../useLoad";
import { Info, Problem } from "./Notice";

// How often a queued or running run is re-read. Progress comes only from the
// server's frame counts (check 7.1); nothing here advances on a timer.
let pollMs = 1000;
export function setPollIntervalForTests(ms: number) {
  pollMs = ms;
}

const ACTIVE: PoseRun["state"][] = ["queued", "running"];

export function ProgressText({ run }: { run: PoseRun }) {
  const total = run.frames_total;
  if (typeof total === "number") {
    return (
      <>
        <progress max={total} value={run.frames_done} aria-label="Frames processed" />{" "}
        <span data-testid="progress">
          {run.frames_done} of {total} frames processed
        </span>
      </>
    );
  }
  // Total not known in advance: a count, not a bar (contract 3.3).
  return <span data-testid="progress">{run.frames_done} frames processed so far (total not known yet)</span>;
}

export function ThreeDUnavailable({ run, testId = "no-3d" }: { run: Pick<PoseRun, "stages">; testId?: string }) {
  const s = run.stages?.pose_3d_estimated;
  if (!s || s.state !== "failed") return null;
  return (
    <Info>
      <span data-testid={testId}>Estimated 3D unavailable for this recording.</span> {s.reason} Video and 2D stay available.
    </Info>
  );
}

function RunState({ run }: { run: PoseRun }) {
  switch (run.state) {
    case "queued":
      return <p>Waiting to start.</p>;
    case "running":
      return (
        <p>
          <ProgressText run={run} />
        </p>
      );
    case "complete":
      return (
        <>
          <p data-testid="run-complete">Processed: {run.frames_done} frames.</p>
          <ThreeDUnavailable run={run} />
        </>
      );
    case "failed":
      return (
        <Problem>
          Processing stopped. {run.failure_reason ?? "No reason was recorded."} The original and any earlier runs are kept.
        </Problem>
      );
    case "cancelled":
      return <Info>Processing was stopped. {run.failure_reason ?? ""}</Info>;
  }
}

export function ProcessingPanel({ recording }: { recording: RecordingView }) {
  const [runs, setRuns] = useState<PoseRun[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const reviewable = recording.level_reached === "basic";
  const id = recording.recording_id;

  useEffect(() => {
    if (!reviewable) return;
    let live = true;
    pose
      .runs(id)
      .then((r) => live && setRuns(r.pose_runs))
      .catch((e) => live && setProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [id, reviewable]);

  const latest = runs && runs.length > 0 ? runs[runs.length - 1] : null;
  const latestActive = latest !== null && ACTIVE.includes(latest.state);

  // Re-read the latest run while it is queued or running.
  useEffect(() => {
    if (!latest || !latestActive) return;
    const t = setTimeout(async () => {
      try {
        const fresh = await pose.run(latest.pose_run_id);
        setRuns((rs) => (rs ? rs.map((r) => (r.pose_run_id === fresh.pose_run_id ? fresh : r)) : rs));
      } catch (e) {
        setProblem(messageOf(e));
      }
    }, pollMs);
    return () => clearTimeout(t);
  }, [latest, latestActive]);

  if (!reviewable) {
    if (recording.level_reached === "stored_only") return null;
    return (
      <section aria-label="Processing">
        <h4>Processing for review</h4>
        <p className="muted">Processing becomes possible once the evidence check reaches Basic.</p>
      </section>
    );
  }

  async function start() {
    setBusy(true);
    setProblem(null);
    try {
      const run = await pose.process(id);
      setRuns((rs) => [...(rs ?? []), run]);
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  const completed = (runs ?? []).filter((r) => r.state === "complete" && r.pose_file_available);
  const lastComplete = completed.length > 0 ? completed[completed.length - 1] : null;
  const earlier = runs ? runs.slice(0, -1) : [];

  return (
    <section aria-label="Processing">
      <h4>Processing for review</h4>
      {runs === null && !problem && <p>Reading processing runs…</p>}
      {runs !== null && latest === null && <p>Not processed yet.</p>}
      {latest && <RunState run={latest} />}
      {runs !== null && !latestActive && (
        <button type="button" onClick={start} disabled={busy}>
          {busy ? "Starting…" : latest ? "Process again" : "Process for review"}
        </button>
      )}
      {lastComplete && (
        <p>
          <Link to={`/recordings/${id}/review?run=${lastComplete.pose_run_id}`}>Open review</Link>
        </p>
      )}
      {earlier.length > 0 && (
        <details>
          <summary>Earlier runs, all kept ({earlier.length})</summary>
          <ul>
            {earlier.map((r) => (
              <li key={r.pose_run_id}>
                {r.created_at.slice(0, 16).replace("T", " ")}: {r.state}
                {r.failure_reason ? `. ${r.failure_reason}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
      <Problem>{problem}</Problem>
    </section>
  );
}
