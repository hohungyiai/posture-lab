import type { LandmarkMove, LandmarkStatus, PoseFrame, Region } from "../api";

// Pairs of landmark indices joined by a line, in MediaPipe Pose Landmarker's
// 33-point layout (the order of landmark_names in the pose file).
export const BONES: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 7], [0, 4], [4, 5], [5, 6], [6, 8], [9, 10],
  [11, 12], [11, 13], [13, 15], [15, 17], [15, 19], [15, 21], [17, 19],
  [12, 14], [14, 16], [16, 18], [16, 20], [16, 22], [18, 20],
  [11, 23], [12, 24], [23, 24],
  [23, 25], [25, 27], [27, 29], [29, 31], [27, 31],
  [24, 26], [26, 28], [28, 30], [30, 32], [28, 32],
];

export const REGION_ORDER: Region[] = ["head", "trunk", "left_arm", "right_arm", "left_leg", "right_leg"];

export const REGION_LABEL: Record<Region, string> = {
  head: "Head",
  trunk: "Trunk",
  left_arm: "Left arm",
  right_arm: "Right arm",
  left_leg: "Left leg",
  right_leg: "Right leg",
};

export const STATUS_LABEL: Record<LandmarkStatus, string> = {
  seen: "seen",
  inferred: "inferred",
  unavailable: "unavailable",
};

export interface DrawnPoint {
  index: number;
  status: "seen" | "inferred";
  x: number;
  y: number;
  /** Shown at a position the coach moved it to; the model's own output is kept in the pose file. */
  moved?: boolean;
}

/**
 * Points that may be drawn (check 8.4): unavailable points and points without
 * display coordinates are left out entirely. Nothing is read from model_raw.
 */
export function drawable2d(frame: PoseFrame | undefined): DrawnPoint[] {
  if (!frame?.landmarks_2d) return [];
  const out: DrawnPoint[] = [];
  for (const lm of frame.landmarks_2d) {
    if (lm.status === "unavailable" || lm.x_px === null || lm.y_px === null) continue;
    out.push({ index: lm.index, status: lm.status, x: lm.x_px, y: lm.y_px });
  }
  return out;
}

export type View3D = "front" | "side";

/** Estimated 3D points projected for display: front uses (x, y), side uses (z, y). */
export function drawable3d(frame: PoseFrame | undefined, view: View3D): DrawnPoint[] {
  if (!frame?.landmarks_3d_estimated) return [];
  const out: DrawnPoint[] = [];
  for (const lm of frame.landmarks_3d_estimated) {
    if (lm.status === "unavailable" || lm.x === null || lm.y === null || lm.z === null) continue;
    out.push({ index: lm.index, status: lm.status, x: view === "front" ? lm.x : lm.z, y: lm.y });
  }
  return out;
}

/** A line is drawn only when both ends are drawn; it is styled inferred if either end is. */
export function bonesFor(points: DrawnPoint[]) {
  const byIndex = new Map(points.map((p) => [p.index, p]));
  const out: { a: DrawnPoint; b: DrawnPoint; inferred: boolean; moved: boolean }[] = [];
  for (const [i, j] of BONES) {
    const a = byIndex.get(i);
    const b = byIndex.get(j);
    if (a && b)
      out.push({ a, b, inferred: a.status === "inferred" || b.status === "inferred", moved: Boolean(a.moved || b.moved) });
  }
  return out;
}

/**
 * Index of the pose frame nearest a video time. Nearest, not "last not after",
 * because a browser may report a seek target a few microseconds early.
 * Frames without a timestamp are skipped.
 */
export function frameAtTime(frames: PoseFrame[], seconds: number): number {
  let best = 0;
  let gap = Infinity;
  for (let i = 0; i < frames.length; i++) {
    const t = frames[i].pts_seconds;
    if (t === null) continue;
    const d = Math.abs(t - seconds);
    if (d < gap) {
      gap = d;
      best = i;
    }
  }
  return best;
}

/** One fixed box around every drawn estimated 3D point in the run, so the view does not jump between frames. */
export function bounds3d(frames: PoseFrame[], view: View3D) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const f of frames) {
    for (const p of drawable3d(f, view)) {
      minX = Math.min(minX, p.x);
      maxX = Math.max(maxX, p.x);
      minY = Math.min(minY, p.y);
      maxY = Math.max(maxY, p.y);
    }
  }
  if (!Number.isFinite(minX)) return null;
  const pad = Math.max(maxX - minX, maxY - minY, 1e-3) * 0.1;
  return { x: minX - pad, y: minY - pad, w: maxX - minX + 2 * pad, h: maxY - minY + 2 * pad };
}

/** The latest move of each landmark, keyed "frame:landmark". */
export function latestMoves(moves: LandmarkMove[]): Map<string, LandmarkMove> {
  const out = new Map<string, LandmarkMove>();
  for (const m of moves) {
    const k = `${m.frame_index}:${m.landmark_index}`;
    const prev = out.get(k);
    if (!prev || m.version > prev.version) out.set(k, m);
  }
  return out;
}

/** Drawn 2D points with the coach's latest moves applied. Only drawn points can have moves. */
export function withMoves(points: DrawnPoint[], frameIndex: number, latest: Map<string, LandmarkMove>): DrawnPoint[] {
  return points.map((p) => {
    const m = latest.get(`${frameIndex}:${p.index}`);
    return m ? { ...p, x: m.x_px, y: m.y_px, moved: true } : p;
  });
}
