import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { media, pose, review, type LandmarkMove, type Observation, type PoseFile, type PoseRun } from "../api";
import { Info, Problem } from "../components/Notice";
import { ThreeDUnavailable } from "../components/ProcessingPanel";
import {
  REGION_LABEL,
  REGION_ORDER,
  STATUS_LABEL,
  bounds3d,
  drawable2d,
  drawable3d,
  frameAtTime,
  latestMoves,
  withMoves,
  type View3D,
} from "../review/skeleton";
import { MovePointPanel } from "../review/MovePointPanel";
import { ObservationsPanel } from "../review/ObservationsPanel";
import { SkeletonSvg } from "../review/SkeletonSvg";
import { messageOf, useLoad } from "../useLoad";

type ViewMode = "video" | "video_2d" | "estimated_3d";

const VIEW_LABEL: Record<ViewMode, string> = {
  video: "Video only",
  video_2d: "Video with 2D skeleton",
  estimated_3d: "Estimated 3D skeleton",
};

const SUBJECT_LABEL = { yes: "Yes", no: "No", not_assessed: "Not checked (frame not decoded)" } as const;

function seconds(t: number | null) {
  return t === null ? "unknown" : `${t.toFixed(3)} s`;
}

export function ReviewPage() {
  const { recordingId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const recording = useLoad(() => media.recording(recordingId), [recordingId]);
  const runs = useLoad(() => pose.runs(recordingId), [recordingId]);

  const allRuns: PoseRun[] = runs.data?.pose_runs ?? [];
  const complete = allRuns.filter((r) => r.state === "complete" && r.pose_file_available);
  const requested = params.get("run");
  const runId = complete.find((r) => r.pose_run_id === requested)?.pose_run_id ?? complete[complete.length - 1]?.pose_run_id ?? null;
  const notShown = allRuns.filter((r) => !complete.includes(r));

  const [file, setFile] = useState<PoseFile | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!runId) return;
    let live = true;
    setFile(null);
    setFileProblem(null);
    pose
      .file(runId)
      .then((f) => live && setFile(f))
      .catch((e) => live && setFileProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [runId]);

  if (recording.problem) return <Problem>{recording.problem}</Problem>;
  if (runs.problem) return <Problem>{runs.problem}</Problem>;
  const rec = recording.data;
  if (!rec || !runs.data) return <p>Reading the recording…</p>;

  return (
    <div className="review">
      <p>
        <Link to={`/sessions/${rec.session_id}`}>Back to session</Link>
      </p>
      <h1>Review: {rec.original_filename}</h1>
      <p className="muted">
        Each recording is reviewed in its own player. Recordings are never played on a shared timeline.
      </p>

      {complete.length > 1 && (
        <label>
          Processing run{" "}
          <select value={runId ?? ""} onChange={(e) => setParams({ run: e.target.value })}>
            {complete.map((r) => (
              <option key={r.pose_run_id} value={r.pose_run_id}>
                {r.created_at.slice(0, 16).replace("T", " ")}, {String(r.provenance?.model_version ?? "model version unknown")}
              </option>
            ))}
          </select>
        </label>
      )}
      {notShown.length > 0 && (
        <details open={complete.length === 0}>
          <summary>Runs without a pose file ({notShown.length}), kept and listed here</summary>
          <ul data-testid="other-runs">
            {notShown.map((r) => (
              <li key={r.pose_run_id}>
                {r.created_at.slice(0, 16).replace("T", " ")}: {r.state}
                {r.failure_reason ? `. ${r.failure_reason}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}

      {complete.length === 0 && <Info>This recording has no finished processing run yet, so only the original video is shown.</Info>}
      {fileProblem && <Problem>{fileProblem}</Problem>}

      <Workspace
        recordingId={recordingId}
        runId={runId}
        file={file}
        requestedFrame={params.get("frame")}
        onOpenOtherRun={(o) => setParams({ run: o.pose_run_id, frame: String(o.frame_start) })}
      />
    </div>
  );
}

function Workspace({
  recordingId,
  runId,
  file,
  requestedFrame,
  onOpenOtherRun,
}: {
  recordingId: string;
  /** The run the pose file was fetched for. Used for every call, never the id written inside the file. */
  runId: string | null;
  file: PoseFile | null;
  requestedFrame: string | null;
  onOpenOtherRun: (o: Observation) => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [mode, setMode] = useState<ViewMode>("video_2d");
  const [view3d, setView3d] = useState<View3D>("front");
  const [frameIdx, setFrameIdx] = useState(0);
  const frames = file?.frames ?? [];
  const frame = frames[frameIdx];
  const has3d = file?.stages.pose_3d_estimated.state === "complete";
  const box3d = useMemo(() => (file ? bounds3d(file.frames, view3d) : null), [file, view3d]);

  // Coach's point moves for this run (8.5). Shown by default; the model's output is one click away.
  const [moves, setMoves] = useState<LandmarkMove[]>([]);
  const [movesProblem, setMovesProblem] = useState<string | null>(null);
  const [showMoves, setShowMoves] = useState(true);
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<{ x: number; y: number } | null>(null);
  const latest = useMemo(() => latestMoves(moves), [moves]);
  useEffect(() => {
    if (!file || !runId) return;
    let live = true;
    setMoves([]);
    review
      .moves(runId)
      .then((r) => live && setMoves(r.corrections))
      .catch((e) => live && setMovesProblem(messageOf(e)));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file]);

  // Open on the frame asked for in the address (an observation's frame, 8.2), else the first.
  useEffect(() => {
    if (!file) return;
    const pos = requestedFrame === null ? -1 : file.frames.findIndex((f) => f.frame_index === Number(requestedFrame));
    if (pos >= 0) goTo(pos);
    else setFrameIdx(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file, requestedFrame]);

  function openObservation(o: Observation) {
    if (!file || o.pose_run_id !== runId) return onOpenOtherRun(o);
    const pos = file.frames.findIndex((f) => f.frame_index === o.frame_start);
    if (pos >= 0) goTo(pos);
  }

  // While a seek started by the frame controls is in flight, the frame they chose stands.
  const seekingTo = useRef<number | null>(null);

  // Video drives the frame shown while it plays or after the coach scrubs.
  function syncFromVideo() {
    const v = videoRef.current;
    if (!v || frames.length === 0) return;
    if (seekingTo.current !== null) return;
    setFrameIdx(frameAtTime(frames, v.currentTime));
  }

  function onSeeked() {
    if (seekingTo.current !== null) {
      seekingTo.current = null;
      return;
    }
    syncFromVideo();
  }

  // Frame controls drive the video: seek to that frame's presentation timestamp.
  function goTo(i: number) {
    if (frames.length === 0) return;
    const next = Math.max(0, Math.min(frames.length - 1, i));
    setFrameIdx(next);
    const t = frames[next].pts_seconds;
    const v = videoRef.current;
    if (v && t !== null) {
      v.pause();
      seekingTo.current = next;
      v.currentTime = t;
    }
  }

  const width = file?.video.width_px ?? 16;
  const height = file?.video.height_px ?? 9;

  return (
    <>
      {file?.is_example && (
        <p className="example-banner" role="note" data-testid="example-banner">
          {file.example_notice ?? "Example data, not a result"}
        </p>
      )}

      {file && <ThreeDUnavailable run={file} />}
      {file && <TrackingNote file={file} goTo={goTo} />}

      {file && (
        <fieldset className="view-switch">
          <legend>View</legend>
          {(Object.keys(VIEW_LABEL) as ViewMode[]).map((m) => (
            <label key={m} className="choice">
              <input type="radio" name="view" value={m} checked={mode === m} onChange={() => setMode(m)} />
              {VIEW_LABEL[m]}
            </label>
          ))}
        </fieldset>
      )}

      <div className={mode === "estimated_3d" ? "review-grid with-3d" : "review-grid"}>
        {/* The original video is always on screen (check 9.1). */}
        <div className="video-wrap">
          <video
            ref={videoRef}
            src={pose.originalUrl(recordingId)}
            controls
            preload="metadata"
            onTimeUpdate={syncFromVideo}
            onSeeked={onSeeked}
            data-testid="original-video"
            aria-label="Original video"
          />
          {file && mode === "video_2d" && (
            <SkeletonSvg
              points={showMoves && frame ? withMoves(drawable2d(frame), frame.frame_index, latest) : drawable2d(frame)}
              onPick={picking ? (x, y) => setPicked({ x, y }) : undefined}
              viewBox={`0 0 ${width} ${height}`}
              radius={Math.max(3, width * 0.005)}
              className="overlay"
              label={`2D skeleton on frame ${frame?.frame_index ?? ""}`}
              testId="overlay-2d"
            />
          )}
        </div>

        {file && mode === "estimated_3d" && (
          <div className="panel-3d">
            <p className="label-3d" data-testid="label-3d">
              Estimated 3D, not a measurement
            </p>
            {!has3d ? (
              <ThreeDUnavailable run={file} testId="no-3d-panel" />
            ) : (
              <>
                <div className="frame-nav">
                  <label className="choice">
                    <input type="radio" name="view3d" checked={view3d === "front"} onChange={() => setView3d("front")} /> Front (x, y)
                  </label>
                  <label className="choice">
                    <input type="radio" name="view3d" checked={view3d === "side"} onChange={() => setView3d("side")} /> Side (z, y)
                  </label>
                </div>
                {box3d && drawable3d(frame, view3d).length > 0 ? (
                  <SkeletonSvg
                    points={drawable3d(frame, view3d)}
                    viewBox={`${box3d.x} ${box3d.y} ${box3d.w} ${box3d.h}`}
                    radius={Math.max(box3d.w, box3d.h) * 0.012}
                    className="skeleton-3d"
                    label={`Estimated 3D skeleton on frame ${frame?.frame_index ?? ""}`}
                    testId="view-3d"
                  />
                ) : (
                  <p data-testid="no-3d-frame">The model produced no estimated 3D points for this frame.</p>
                )}
                <p className="hint">
                  Units: {String(file.coordinate_frames.landmarks_3d_estimated?.units ?? "unknown")}.{" "}
                  {String(file.coordinate_frames.landmarks_3d_estimated?.note ?? "")}
                </p>
              </>
            )}
          </div>
        )}
      </div>

      {file && frame && (
        <>
          <div className="frame-nav">
            <button type="button" onClick={() => goTo(frameIdx - 1)} disabled={frameIdx === 0}>
              Previous frame
            </button>
            <button type="button" onClick={() => goTo(frameIdx + 1)} disabled={frameIdx >= frames.length - 1}>
              Next frame
            </button>
            <label>
              Frame{" "}
              <input
                type="number"
                min={frames[0].frame_index}
                max={frames[frames.length - 1].frame_index}
                value={frame.frame_index}
                onChange={(e) => {
                  // The box holds a frame number; look up its position, since numbering need not start at 0.
                  const pos = frames.findIndex((f) => f.frame_index === Number(e.target.value));
                  if (pos >= 0) goTo(pos);
                }}
                aria-label="Frame number"
              />
            </label>
            <span data-testid="frame-info">
              Frame {frame.frame_index} (frames {frames[0].frame_index} to {frames[frames.length - 1].frame_index}), presentation time{" "}
              {seconds(frame.pts_seconds)}
            </span>
          </div>

          {frame.subject_detected !== "yes" && (
            <p className="notice notice-blocked" data-testid="not-found-on-frame">
              {frame.subject_detected === "no"
                ? "Athlete not found on this frame. Nothing is drawn for it."
                : "This frame could not be decoded, so it was not checked for the athlete. Nothing is drawn for it."}
            </p>
          )}
          {typeof frame.people_detected === "number" && frame.people_detected > 1 && (
            <p className="notice notice-info" data-testid="several-on-frame">
              {frame.people_detected} people found on this frame. Check that the skeleton is on the athlete.
            </p>
          )}

          <section aria-label="This frame">
            <dl className="facts">
              <dt>Athlete found on this frame</dt>
              <dd data-testid="subject-on-frame">{SUBJECT_LABEL[frame.subject_detected]}</dd>
              {frame.failure_reason && (
                <>
                  <dt>Problem with this frame</dt>
                  <dd>{frame.failure_reason}</dd>
                </>
              )}
            </dl>
            <table className="facts-table regions" aria-label="Body regions on this frame">
              <thead>
                <tr>
                  <th scope="col">Body region</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {REGION_ORDER.map((r) => {
                  const s = frame.region_status?.[r] ?? "unavailable";
                  return (
                    <tr key={r}>
                      <th scope="row">{REGION_LABEL[r]}</th>
                      <td className={`status status-${s}`} data-testid={`region-${r}`}>
                        {STATUS_LABEL[s]}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="hint legend">
              <span className="key key-seen" aria-hidden="true" /> Seen: solid dot.{" "}
              <span className="key key-inferred" aria-hidden="true" /> Inferred: hollow dashed ring, a position the model
              guessed for a part it could not see clearly. Unavailable points are not drawn.
            </p>
          </section>

          {mode === "video_2d" && (
            <>
              <label className="choice">
                <input type="checkbox" checked={!showMoves} onChange={(e) => setShowMoves(!e.target.checked)} />
                Show the model's output only (hide points moved by the coach)
              </label>
              <p className="hint legend">
                <span className="key key-moved" aria-hidden="true" /> Square: a point the coach moved, with dotted yellow lines to it. The
                model's own output is kept and is shown when the box above is ticked.
              </p>
              <MovePointPanel
                runId={runId!}
                file={file}
                frame={frame}
                moves={moves}
                onMoved={(m) => {
                  setMoves((ms) => [...ms, m]);
                  setShowMoves(true);
                }}
                picked={picked}
                onPicking={(on) => {
                  setPicking(on);
                  setPicked(null);
                }}
              />
              <Problem>{movesProblem}</Problem>
            </>
          )}

          <ObservationsPanel recordingId={recordingId} runId={runId!} frame={frame} onOpen={openObservation} />

          <Provenance file={file} />
        </>
      )}
    </>
  );
}

function Provenance({ file }: { file: PoseFile }) {
  const p = file.provenance as Record<string, unknown>;
  const rules = file.status_rules as Record<string, unknown>;
  return (
    <details>
      <summary>Where these points come from</summary>
      <dl className="facts settings">
        <dt>Model</dt>
        <dd>
          {String(p.model_name ?? "unknown")}, version {String(p.model_version ?? "unknown")}
        </dd>
        <dt>Model file SHA-256</dt>
        <dd>
          <code>{String(p.model_file_sha256 ?? "unknown")}</code>
        </dd>
        <dt>Processing code version</dt>
        <dd>
          <code>{String(p.code_version ?? "unknown")}</code>
        </dd>
        <dt>Original file SHA-256</dt>
        <dd>
          <code>{file.source.original_sha256}</code>
        </dd>
        <dt>How seen, inferred and unavailable are decided</dt>
        <dd>
          {String(rules.landmark_rule ?? "unknown")} {String(rules.region_rule ?? "")}{" "}
          {"These cut-offs are engineering defaults, not a validated threshold."}
        </dd>
      </dl>
    </details>
  );
}

/**
 * How the athlete is followed (PR 10 review): by position, not identity. Lists
 * the frames where the athlete was not found or not checked, and frames with
 * several people, so a coach can jump to each one.
 */
function TrackingNote({ file, goTo }: { file: PoseFile; goTo: (i: number) => void }) {
  const notFound = file.frames.map((f, i) => ({ f, i })).filter(({ f }) => f.subject_detected !== "yes");
  const several = file.frames.map((f, i) => ({ f, i })).filter(({ f }) => typeof f.people_detected === "number" && f.people_detected > 1);
  const chosen = file.subject?.selection === "coach_selected";
  const jumpList = (items: { f: PoseFile["frames"][number]; i: number }[], testId: string) => (
    <ul className="frame-list" data-testid={testId}>
      {items.map(({ f, i }) => (
        <li key={f.frame_index}>
          <button type="button" className="link-button" onClick={() => goTo(i)}>
            Frame {f.frame_index}
          </button>
          {f.subject_detected === "not_assessed" ? " (not decoded)" : ""}
        </li>
      ))}
    </ul>
  );
  return (
    <section aria-label="How the athlete is followed" className="tracking-note">
      {(chosen || several.length > 0) && (
        <p className="notice notice-info" data-testid="followed-by-position">
          The athlete is followed from frame to frame by position, not by identity. If someone else moves into the place the
          athlete left, that person may be followed instead. Check the frames where more than one person was found.
        </p>
      )}
      <p data-testid="not-found-count">
        Athlete not found or not checked on {notFound.length} of {file.frames.length} frames.
      </p>
      {notFound.length > 0 && (
        <details open={notFound.length <= 20}>
          <summary>Frames without the athlete ({notFound.length})</summary>
          {jumpList(notFound, "not-found-frames")}
        </details>
      )}
      {several.length > 0 && (
        <details>
          <summary>Frames with more than one person ({several.length})</summary>
          {jumpList(several, "several-frames")}
        </details>
      )}
    </section>
  );
}
