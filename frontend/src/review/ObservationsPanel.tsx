import { useEffect, useState } from "react";
import { review, type Observation, type PoseFrame } from "../api";
import { Problem } from "../components/Notice";
import { messageOf } from "../useLoad";
import { REGION_LABEL, REGION_ORDER, STATUS_LABEL } from "./skeleton";

function at(t: number | null) {
  return t === null ? "time unknown" : `${t.toFixed(3)} s`;
}

export function whereText(o: Observation) {
  return o.frame_start === o.frame_end
    ? `Frame ${o.frame_start}, ${at(o.pts_seconds_start)}`
    : `Frames ${o.frame_start} to ${o.frame_end}, ${at(o.pts_seconds_start)} to ${at(o.pts_seconds_end)}`;
}

function regionsText(o: Observation) {
  const parts = REGION_ORDER.filter((r) => o.region_status.at_start?.[r]).map(
    (r) => `${REGION_LABEL[r]} ${STATUS_LABEL[o.region_status.at_start[r]!]}`,
  );
  return parts.join(", ");
}

/**
 * Observations (8.1, 8.2): a frame or range the coach picks, with notes. The
 * system never proposes one. Each links back to its exact frame.
 */
export function ObservationsPanel({
  recordingId,
  runId,
  frame,
  onOpen,
}: {
  recordingId: string;
  runId: string;
  frame: PoseFrame;
  onOpen: (o: Observation) => void;
}) {
  const [list, setList] = useState<Observation[] | null>(null);
  const [start, setStart] = useState<number | null>(null);
  const [end, setEnd] = useState<number | null>(null);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    review
      .observations(recordingId)
      .then((r) => live && setList(r.observations))
      .catch((e) => live && setProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [recordingId]);

  const from = start ?? frame.frame_index;
  const to = end ?? from;
  const reversed = to < from;

  async function save() {
    setBusy(true);
    setProblem(null);
    try {
      const o = await review.saveObservation({ pose_run_id: runId, frame_start: from, frame_end: to === from ? null : to, notes });
      setList((l) => [...(l ?? []), o]);
      setNotes("");
      setStart(null);
      setEnd(null);
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="obs-h" className="observations">
      <h2 id="obs-h">Observations</h2>
      <fieldset>
        <legend>New observation</legend>
        <p data-testid="obs-range">
          {from === to ? `Covers frame ${from}.` : reversed ? `The end frame ${to} comes before the start frame ${from}.` : `Covers frames ${from} to ${to}.`}
        </p>
        <div className="frame-nav">
          <button type="button" onClick={() => setStart(frame.frame_index)}>
            Start at this frame
          </button>
          <button type="button" onClick={() => setEnd(frame.frame_index)}>
            End at this frame
          </button>
          {(start !== null || end !== null) && (
            <button
              type="button"
              onClick={() => {
                setStart(null);
                setEnd(null);
              }}
            >
              Use the current frame only
            </button>
          )}
        </div>
        <label>
          Notes
          <textarea value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={4000} />
        </label>
        <p className="hint">Describe what is shown, without judging it. For example: left arm raised to the side, head turned left.</p>
        <button type="button" onClick={save} disabled={busy || reversed}>
          {busy ? "Saving…" : "Save observation"}
        </button>
        <Problem>{problem}</Problem>
      </fieldset>

      {list && list.length === 0 && <p>No observations saved for this recording yet.</p>}
      {list && list.length > 0 && (
        <ol className="obs-list" data-testid="obs-list">
          {list.map((o) => (
            <li key={o.observation_id}>
              <button type="button" className="link-button" onClick={() => onOpen(o)}>
                {whereText(o)}
              </button>
              {o.pose_run_id !== runId && <span className="muted"> (from another processing run)</span>}
              {o.notes && <p className="obs-notes">{o.notes}</p>}
              <p className="hint">
                At the start frame: {regionsText(o) || "no region status recorded"}.
                {o.region_status.frames_in_range > 1 &&
                  ` Athlete not found on ${o.region_status.frames_without_athlete} of ${o.region_status.frames_in_range} frames in the range; ${o.region_status.frames_not_checked === undefined ? "not-checked count not recorded" : `not checked on ${o.region_status.frames_not_checked}`}.`}{" "}
                Saved by {o.created_by}, {o.created_at.slice(0, 16).replace("T", " ")}.
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
