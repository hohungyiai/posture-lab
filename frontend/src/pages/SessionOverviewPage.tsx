import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiProblem, api, media, pose, review, type Observation, type PoseRun, type RecordingView } from "../api";
import { ExportPanel } from "../components/ExportPanel";
import { Info, Problem } from "../components/Notice";
import { AIM_LABEL, DATE_SOURCE_LABEL } from "../labels";
import { whereText } from "../review/ObservationsPanel";
import { REGION_LABEL, REGION_ORDER, STATUS_LABEL } from "../review/skeleton";
import { messageOf, useLoad } from "../useLoad";

const LEVEL_LABEL: Record<RecordingView["level_reached"], string> = {
  not_assessed: "Not checked yet",
  basic: "Basic",
  stored_only: "Stored only",
};

const RUN_STATE: Record<PoseRun["state"], string> = {
  queued: "Waiting to start",
  running: "Processing",
  complete: "Processed",
  failed: "Failed",
  cancelled: "Stopped",
};

/** A read that failed. Only a consent refusal is labelled Restricted; anything else is a failure. */
interface ReadProblem {
  restricted: boolean;
  message: string;
}

function problemOf(e: unknown): ReadProblem {
  return { restricted: e instanceof ApiProblem && e.code === "consent_scope_missing", message: messageOf(e) };
}

function ProblemText({ p, testId }: { p: ReadProblem; testId: string }) {
  return p.restricted ? (
    <span className="restricted" data-testid={testId}>
      Restricted. {p.message}
    </span>
  ) : (
    <span className="failed" data-testid={testId}>
      Could not be read. {p.message}
    </span>
  );
}

interface Detail {
  runs: PoseRun[] | null;
  runsProblem: ReadProblem | null;
  observations: Observation[] | null;
  observationsProblem: ReadProblem | null;
}

const EMPTY: Detail = { runs: null, runsProblem: null, observations: null, observationsProblem: null };

/**
 * Session overview (stage 11). Every recording is listed with its level,
 * processing status, failures with reasons and observations. Failed, inferred,
 * unavailable and restricted items are listed beside the rest (11.2), missing
 * values are written as missing (11.3), and there is no summary score, grade,
 * traffic light or ranking (11.4).
 */
export function SessionOverviewPage() {
  const { sessionId = "" } = useParams();
  const navigate = useNavigate();
  const session = useLoad(() => api.session(sessionId), [sessionId]);
  const recordings = useLoad(() => media.list(sessionId), [sessionId]);
  const [details, setDetails] = useState<Record<string, Detail>>({});
  const [chosen, setChosen] = useState<string[]>([]);

  useEffect(() => {
    const recs = recordings.data?.recordings ?? [];
    let live = true;
    for (const r of recs) {
      const id = r.recording_id;
      const set = (patch: Partial<Detail>) =>
        live &&
        setDetails((d) => ({
          ...d,
          [id]: { ...EMPTY, ...d[id], ...patch },
        }));
      pose
        .runs(id)
        .then((x) => set({ runs: x.pose_runs }))
        .catch((e) => set({ runsProblem: problemOf(e) }));
      review
        .observations(id)
        .then((x) => set({ observations: x.observations }))
        .catch((e) => set({ observationsProblem: problemOf(e) }));
    }
    return () => {
      live = false;
    };
  }, [recordings.data]);

  if (session.problem) return <Problem>{session.problem}</Problem>;
  const s = session.data;
  if (!s) return <p>Reading the session…</p>;

  function toggle(id: string) {
    setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id].slice(-2)));
  }

  return (
    <div className="overview">
      <p>
        <Link to={`/sessions/${s.id}`}>Back to session</Link>
      </p>
      <h1>Session overview, date {s.session_date}</h1>
      <dl className="facts">
        <dt>Date source</dt>
        <dd>{DATE_SOURCE_LABEL[s.date_source]}</dd>
        <dt>Aim</dt>
        <dd>{AIM_LABEL[s.stated_aim]}</dd>
      </dl>
      <p className="muted">
        Every recording is listed, including ones that failed or could not be reviewed. Nothing here judges the athlete or their posture.
      </p>

      {recordings.problem && <Problem>{recordings.problem}</Problem>}
      {recordings.data?.recordings.length === 0 && <p>No recordings in this session.</p>}

      {recordings.data?.recordings.map((r) => {
        const d = details[r.recording_id];
        const latest = d?.runs && d.runs.length > 0 ? d.runs[d.runs.length - 1] : null;
        return (
          <article key={r.recording_id} className="recording-card" data-testid="overview-recording" aria-label={`Overview of ${r.original_filename}`}>
            <h2>{r.original_filename}</h2>
            <dl className="facts">
              <dt>Level reached</dt>
              <dd data-testid="ov-level">
                {LEVEL_LABEL[r.level_reached]}
                {r.level_reason ? `. ${r.level_reason}` : ""}
              </dd>
              <dt>Evidence check</dt>
              <dd>
                {r.intake.state === "failed"
                  ? `Could not run. ${r.intake.failure_reason ?? "No reason was recorded."}`
                  : r.intake.state === "complete"
                    ? "Done"
                    : "Not run"}
              </dd>
              <dt>Processing</dt>
              <dd data-testid="ov-processing">
                {d?.runsProblem ? (
                  <ProblemText p={d.runsProblem} testId="ov-runs-problem" />
                ) : !d?.runs ? (
                  "Reading…"
                ) : latest === null ? (
                  "Not processed"
                ) : (
                  <>
                    {RUN_STATE[latest.state]}
                    {latest.failure_reason ? `. ${latest.failure_reason}` : ""}
                    {latest.stages?.pose_3d_estimated?.state === "failed" &&
                      `. Estimated 3D unavailable for this recording. ${latest.stages.pose_3d_estimated.reason ?? ""}`}
                  </>
                )}
              </dd>
            </dl>
            {d?.runs && d.runs.length > 1 && (
              <details>
                <summary>All processing runs ({d.runs.length})</summary>
                <ul data-testid="ov-runs">
                  {d.runs.map((x) => (
                    <li key={x.pose_run_id}>
                      {x.created_at.slice(0, 16).replace("T", " ")}: {RUN_STATE[x.state]}
                      {x.failure_reason ? `. ${x.failure_reason}` : ""}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {latest?.pose_file_available && (
              <p>
                <Link to={`/recordings/${r.recording_id}/review?run=${latest.pose_run_id}`}>Open review</Link>
              </p>
            )}

            <h3>Observations</h3>
            {d?.observationsProblem && (
              <p>
                <ProblemText p={d.observationsProblem} testId="ov-obs-problem" />
              </p>
            )}
            {d?.observations && d.observations.length === 0 && <p>None saved.</p>}
            {d?.observations && d.observations.length > 0 && (
              <ul className="obs-list" data-testid="ov-observations">
                {d.observations.map((o) => (
                  <li key={o.observation_id}>
                    <label className="choice">
                      <input
                        type="checkbox"
                        checked={chosen.includes(o.observation_id)}
                        onChange={() => toggle(o.observation_id)}
                        aria-label={`Choose ${whereText(o)} to compare`}
                      />
                      <Link to={`/recordings/${r.recording_id}/review?run=${o.pose_run_id}&frame=${o.frame_start}`}>{whereText(o)}</Link>
                    </label>
                    {o.notes && <p className="obs-notes">{o.notes}</p>}
                    <table className="facts-table regions" aria-label={`Body regions at the start of ${whereText(o)}`}>
                      <tbody>
                        {REGION_ORDER.map((reg) => {
                          const st = o.region_status.at_start?.[reg];
                          return (
                            <tr key={reg}>
                              <th scope="row">{REGION_LABEL[reg]}</th>
                              <td className={st ? `status status-${st}` : "status"}>{st ? STATUS_LABEL[st] : "missing"}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    {o.region_status.frames_in_range > 1 && (
                      <p className="hint">
                        Over {o.region_status.frames_in_range} frames: athlete not found on {o.region_status.frames_without_athlete},{" "}
                        {o.region_status.frames_not_checked === undefined
                          ? "not-checked count not recorded"
                          : `not checked on ${o.region_status.frames_not_checked}`}
                        .
                      </p>
                    )}
                    <p>
                      <Link to={`/compare?a=${o.observation_id}`}>Compare with another observation of this athlete</Link>
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </article>
        );
      })}

      <ExportPanel sessionId={s.id} participantId={s.participant_id} />

      {chosen.length > 0 && (
        <div className="sticky-bar">
          {chosen.length === 1 ? (
            <Info>One observation chosen. Choose one more to place them side by side.</Info>
          ) : (
            <button type="button" onClick={() => navigate(`/compare?a=${chosen[0]}&b=${chosen[1]}`)}>
              Place the two chosen side by side
            </button>
          )}
        </div>
      )}
    </div>
  );
}
