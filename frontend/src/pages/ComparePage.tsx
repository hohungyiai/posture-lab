import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { compare, media, pose, type ComparisonView, type Observation, type PoseFile } from "../api";
import { Info, Problem } from "../components/Notice";
import { whereText } from "../review/ObservationsPanel";
import { REGION_LABEL, REGION_ORDER, STATUS_LABEL, drawable2d } from "../review/skeleton";
import { SkeletonSvg } from "../review/SkeletonSvg";
import { messageOf } from "../useLoad";

const COMPARISON_LABEL: Record<string, string> = {
  same: "Same",
  differs: "Differs",
  unknown: "Unknown",
  "not compared": "Not compared",
};

/**
 * Comparison (stage 10). Two observations of the same athlete, each in its own
 * box. Never aligned, overlaid or combined, and no numeric difference (10.3).
 */
export function ComparePage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const a = params.get("a");
  const b = params.get("b");
  const savedId = params.get("id");
  const [view, setView] = useState<ComparisonView | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    setView(null);
    setProblem(null);
    const load = savedId ? compare.get(savedId) : a && b ? compare.preview(a, b) : null;
    load?.then((v) => live && setView(v)).catch((e) => live && setProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [a, b, savedId]);

  if (!savedId && a && !b) return <PickSecond first={a} />;
  if (!savedId && !a) return <Problem>Choose two observations to compare from a session overview.</Problem>;
  if (problem) return <Problem>{problem}</Problem>;
  if (!view) return <p>Reading the two observations…</p>;

  async function save() {
    if (!view) return;
    setBusy(true);
    setProblem(null);
    try {
      const saved = await compare.save({ observation_a: view.observation_a.observation_id, observation_b: view.observation_b.observation_id, notes });
      navigate(`/compare?id=${saved.comparison_id}`, { replace: true });
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="compare">
      <p>
        <Link to={`/athletes/${view.participant_id}`}>Back to athlete</Link>
      </p>
      <h1>{view.comparison_id ? "Saved comparison" : "Two observations side by side"}</h1>
      <p className="notice notice-blocked" data-testid="comparability">
        {view.comparability_statement}
      </p>

      <div className="side-by-side">
        <ObservationBox label="A" o={view.observation_a} />
        <ObservationBox label="B" o={view.observation_b} />
      </div>

      <section aria-labelledby="differs-h">
        <h2 id="differs-h">What differs between the two sources</h2>
        <table className="facts-table" data-testid="differences">
          <thead>
            <tr>
              <th scope="col">Aspect</th>
              <th scope="col">A</th>
              <th scope="col">B</th>
              <th scope="col">Same or different</th>
            </tr>
          </thead>
          <tbody>
            {view.differences.map((d) => (
              <tr key={d.aspect}>
                <th scope="row">{d.aspect}</th>
                <td>{String(d.a)}</td>
                <td>{String(d.b)}</td>
                <td>{COMPARISON_LABEL[d.comparison] ?? d.comparison}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="hint" data-testid="limitations">
          {view.limitations}
        </p>
      </section>

      {view.comparison_id ? (
        <>
          {view.notes && (
            <section aria-label="Notes">
              <h2>Notes</h2>
              <p className="obs-notes">{view.notes}</p>
            </section>
          )}
          <p className="muted">
            Saved by {view.created_by}, {view.created_at?.slice(0, 16).replace("T", " ")}. Comparability recorded as not established.
          </p>
        </>
      ) : (
        <section aria-label="Save this comparison">
          <label>
            Notes
            <textarea value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={4000} />
          </label>
          <p className="hint">Describe what is shown in each, without judging either. Words like "differs" or "is shown" fit.</p>
          <button type="button" onClick={save} disabled={busy}>
            {busy ? "Saving…" : "Save comparison"}
          </button>
        </section>
      )}
    </div>
  );
}

function ObservationBox({ label, o }: { label: string; o: Observation }) {
  const [file, setFile] = useState<PoseFile | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const [imageFailed, setImageFailed] = useState(false);
  useEffect(() => {
    let live = true;
    pose
      .file(o.pose_run_id)
      .then((f) => live && setFile(f))
      .catch((e) => live && setFileProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [o.pose_run_id]);
  const frame = file?.frames.find((f) => f.frame_index === o.frame_start);
  const w = file?.video.width_px ?? 16;
  const h = file?.video.height_px ?? 9;

  return (
    <section className="obs-box" aria-label={`Observation ${label}`} data-testid={`box-${label}`}>
      <h2>
        {label}: {whereText(o)}
      </h2>
      {file?.is_example && <p className="example-banner">{file.example_notice ?? "Example data, not a result"}</p>}
      {imageFailed && <p className="muted" data-testid={`no-image-${label}`}>The frame image could not be shown. Frame images need the "process" consent scope, which may not be covered. The skeleton is drawn on a blank frame.</p>}
      <div className="frame-wrap" style={imageFailed ? { aspectRatio: `${w} / ${h}`, background: "#222" } : undefined}>
        {!imageFailed && (
          <img src={media.frameUrl(o.recording_id, o.frame_start)} alt={`Frame ${o.frame_start} of the original video`} onError={() => setImageFailed(true)} />
        )}
        {frame && (
          <SkeletonSvg
            points={drawable2d(frame)}
            viewBox={`0 0 ${w} ${h}`}
            radius={Math.max(3, w * 0.005)}
            className="frame-boxes overlay"
            label={`Model's 2D skeleton on frame ${o.frame_start}`}
            testId={`skeleton-${label}`}
          />
        )}
      </div>
      <p className="hint">Start frame shown, with the model's output only. Points moved by the coach are on the review page.</p>
      <Problem>{fileProblem}</Problem>
      {o.notes && <p className="obs-notes">{o.notes}</p>}
      <table className="facts-table regions" aria-label={`Body regions in observation ${label}`}>
        <tbody>
          {REGION_ORDER.map((r) => {
            const st = o.region_status.at_start?.[r];
            return (
              <tr key={r}>
                <th scope="row">{REGION_LABEL[r]}</th>
                <td className={st ? `status status-${st}` : "status"}>{st ? STATUS_LABEL[st] : "missing"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">
        Saved by {o.created_by}, {o.created_at.slice(0, 16).replace("T", " ")}.
      </p>
    </section>
  );
}

/** Choosing the second observation, from any session of the same athlete. */
function PickSecond({ first }: { first: string }) {
  const navigate = useNavigate();
  const [items, setItems] = useState<Observation[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    compare
      .observationsForFirst(first)
      .then((x) => live && setItems(x))
      .catch((e) => live && setProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [first]);
  if (problem) return <Problem>{problem}</Problem>;
  if (!items) return <p>Reading this athlete's observations…</p>;
  const others = items.filter((o) => o.observation_id !== first);
  return (
    <div>
      <h1>Choose the second observation</h1>
      <Info>Any observation of the same athlete, from this session or another one.</Info>
      {others.length === 0 ? (
        <p>This athlete has no other observation yet.</p>
      ) : (
        <ul className="obs-list" data-testid="pick-second">
          {others.map((o) => (
            <li key={o.observation_id}>
              <button type="button" className="link-button" onClick={() => navigate(`/compare?a=${first}&b=${o.observation_id}`)}>
                {whereText(o)}
              </button>
              {o.notes && <span className="muted"> {o.notes}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
