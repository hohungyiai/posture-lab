import { useEffect, useState } from "react";
import { review, type LandmarkMove, type PoseFile, type PoseFrame } from "../api";
import { Problem } from "../components/Notice";
import { messageOf } from "../useLoad";
import { drawable2d, STATUS_LABEL } from "./skeleton";

function niceName(name: string | undefined, index: number) {
  return name ? name.replace(/_/g, " ") : `point ${index}`;
}

/**
 * Moving a 2D point (8.5). Each save is a new version with who and when. The
 * model's output stays in the pose file, and "Show the model's output only"
 * draws it again. Only drawn points can be moved (unavailable ones are never drawn).
 */
export function MovePointPanel({
  runId,
  file,
  frame,
  moves,
  onMoved,
  picked,
  onPicking,
}: {
  runId: string;
  file: PoseFile;
  frame: PoseFrame;
  moves: LandmarkMove[];
  onMoved: (m: LandmarkMove) => void;
  picked: { x: number; y: number } | null;
  onPicking: (on: boolean) => void;
}) {
  const points = drawable2d(frame);
  const [index, setIndex] = useState<number | null>(null);
  const [x, setX] = useState("");
  const [y, setY] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const chosen = points.find((p) => p.index === index) ?? null;
  const onFrame = moves.filter((m) => m.frame_index === frame.frame_index);

  // A different frame: start again.
  useEffect(() => {
    setIndex(null);
    setProblem(null);
    onPicking(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [frame.frame_index]);

  useEffect(() => {
    if (picked) {
      setX(picked.x.toFixed(1));
      setY(picked.y.toFixed(1));
    }
  }, [picked]);

  function choose(value: string) {
    const i = value === "" ? null : Number(value);
    setIndex(i);
    setProblem(null);
    const latest = onFrame.filter((m) => m.landmark_index === i).sort((a, b) => b.version - a.version)[0];
    const p = points.find((q) => q.index === i);
    setX(latest ? String(latest.x_px) : p ? String(p.x) : "");
    setY(latest ? String(latest.y_px) : p ? String(p.y) : "");
    onPicking(i !== null);
  }

  async function save() {
    if (index === null) return;
    setBusy(true);
    setProblem(null);
    try {
      const m = await review.moveLandmark({
        pose_run_id: runId,
        frame_index: frame.frame_index,
        landmark_index: index,
        x_px: Number(x),
        y_px: Number(y),
      });
      onMoved(m);
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="move-h" className="move-point">
      <h3 id="move-h">Move a point on this frame</h3>
      {points.length === 0 ? (
        <p className="muted">No points are drawn on this frame, so there is nothing to move.</p>
      ) : (
        <>
          <label>
            Point
            <select value={index ?? ""} onChange={(e) => choose(e.target.value)} aria-label="Point to move">
              <option value="">Choose a drawn point</option>
              {points.map((p) => (
                <option key={p.index} value={p.index}>
                  {niceName(file.landmark_names[p.index], p.index)} ({STATUS_LABEL[p.status]})
                </option>
              ))}
            </select>
          </label>
          {chosen && (
            <>
              <p className="hint">Click on the video to place it, or type the position in the original frame's pixel grid.</p>
              <div className="frame-nav">
                <label>
                  Across (x){" "}
                  <input type="number" step="0.1" value={x} onChange={(e) => setX(e.target.value)} aria-label="Across (x)" />
                </label>
                <label>
                  Down (y){" "}
                  <input type="number" step="0.1" value={y} onChange={(e) => setY(e.target.value)} aria-label="Down (y)" />
                </label>
                <button type="button" onClick={save} disabled={busy || x === "" || y === ""}>
                  {busy ? "Saving…" : "Save new position"}
                </button>
              </div>
            </>
          )}
          <Problem>{problem}</Problem>
        </>
      )}
      {onFrame.length > 0 && (
        <details open>
          <summary>Points moved on this frame ({new Set(onFrame.map((m) => m.landmark_index)).size})</summary>
          <ul data-testid="moves-on-frame">
            {onFrame.map((m) => (
              <li key={m.correction_id}>
                {niceName(file.landmark_names[m.landmark_index], m.landmark_index)}, version {m.version}: moved by {m.created_by},{" "}
                {m.created_at.slice(0, 16).replace("T", " ")}. The model's output ({STATUS_LABEL[m.model.status]}) is kept.
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
