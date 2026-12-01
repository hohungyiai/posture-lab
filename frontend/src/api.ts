// Thin client for the Posture Lab API. Errors from either build area share one
// shape: {"detail": {"code", "message", ...}} (docs/contracts/AREA_A_B_INTERFACE.md).

export type Scope = "record" | "process" | "retain" | "export";
export const SCOPES: Scope[] = ["record", "process", "retain", "export"];

export interface Permission {
  allowed: boolean;
  message: string | null;
}

export interface Consent {
  id: string;
  version: number;
  basis: "coach_asserted";
  asserted_by: string;
  asserted_at: string;
  scopes: Record<Scope, boolean>;
  basis_note: string;
  adult_attested: string;
  athlete_confirmed: false;
  status: "active" | "withdrawn";
}

export interface Participant {
  id: string;
  pseudonym: string;
  adult_attested: "not_asked" | "yes" | "no" | "unsure";
  consent_status: string;
  consent: Consent | null;
  permissions: Record<Scope, Permission>;
  created_by: string;
  created_at: string;
}

export interface SessionRecord {
  id: string;
  participant_id: string;
  session_date: string; // ISO date, or "unknown"
  date_source: "entered" | "file_metadata" | "unknown";
  notes: string;
  entry_route: "existing_footage";
  stated_aim: "basic" | "enhanced" | "research";
  highest_level_possible: "basic" | "stored_only";
  level_reason: string | null;
  created_by: string;
  created_at: string;
}

export interface ConsentForm {
  adult_question: string;
  scopes: { key: Scope; label: string }[];
  status_wording: string;
}

export interface SessionOptions {
  entry_routes: { key: string; available: boolean; message?: string }[];
  aims: SessionRecord["stated_aim"][];
  aim_help: string;
  date_sources: SessionRecord["date_source"][];
}

export interface RetentionFlag {
  kind: "deletion_pending" | "past_retention" | "retain_not_covered";
  participant_id: string;
  session_id?: string;
  message: string;
}

export interface Home {
  retention: { retention_days: number | null; retention_message: string | null; flags: RetentionFlag[] };
  participants: Participant[];
}

export class ApiProblem extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

const FALLBACK_MESSAGE = "The request did not go through. Check that the Posture Lab server is running, then try again.";

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiProblem(0, "network", FALLBACK_MESSAGE);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    if (detail && typeof detail === "object" && !Array.isArray(detail) && typeof detail.message === "string") {
      throw new ApiProblem(res.status, String(detail.code ?? "unknown"), detail.message);
    }
    throw new ApiProblem(res.status, "unknown", FALLBACK_MESSAGE);
  }
  return data as T;
}

export const api = {
  home: () => call<Home>("GET", "/home"),
  participants: () => call<Participant[]>("GET", "/participants"),
  participant: (id: string) => call<Participant>("GET", `/participants/${id}`),
  createParticipant: (pseudonym: string | null) => call<Participant>("POST", "/participants", { pseudonym }),
  consentForm: () => call<ConsentForm>("GET", "/consent/form"),
  consentHistory: (id: string) => call<Consent[]>("GET", `/participants/${id}/consent/history`),
  assertConsent: (
    id: string,
    body: { adult_attested: "yes" | "no" | "unsure"; basis_note: string } & Record<Scope, boolean>,
  ) => call<{ participant: Participant; withdrawal_code: string; notice: string }>("POST", `/participants/${id}/consent`, body),
  sessionOptions: () => call<SessionOptions>("GET", "/sessions/options"),
  session: (id: string) => call<SessionRecord>("GET", `/sessions/${id}`),
  sessions: (participantId: string) => call<SessionRecord[]>("GET", `/participants/${participantId}/sessions`),
  createSession: (body: {
    participant_id: string;
    session_date: string | null;
    date_source: SessionRecord["date_source"];
    notes: string;
    stated_aim: SessionRecord["stated_aim"];
  }) => call<SessionRecord>("POST", "/sessions", body),
  settings: () => call<Record<string, string | null>>("GET", "/settings"),
  putSetting: (key: string, value: string | null) => call<{ key: string; value: string | null }>("PUT", `/settings/${key}`, { value }),
  withdraw: (code: string) => call<{ deleted: boolean; message: string }>("POST", "/withdraw", { code }),
  retryPendingDeletions: () => call<{ completed: number }>("POST", "/withdrawals/retry-pending"),
  copiesToDelete: () => call<CopiesToDelete>("GET", "/withdrawals/copies-to-delete"),
  confirmCopiesDeleted: (withdrawalId: string) =>
    call<{ confirmed: number; confirmed_by: string }>("POST", `/withdrawals/${withdrawalId}/copies-deleted`),
};

// ---------- Area A: recordings and intake (docs/contracts/MEDIA_POSE_API.md 3.1, 3.2, 3.4) ----------

export type Unknownable<T> = T | "unknown";

export interface UploadResult {
  recording_id: string | null;
  original_filename: string;
  upload: { state: "received" | "failed"; code?: string; reason: string | null; retry_possible?: boolean };
  review_possible: "not_assessed" | "yes" | "no";
  relationship: "unknown";
}

export interface SubjectChoice {
  selection: "coach_selected" | "single_person_detected" | "none_detected";
  frame_index?: number;
  person_index?: number;
  confirmed_by?: string;
  confirmed_at?: string;
}

export interface Quality {
  decodable: "yes" | "no";
  frames_decoded: Unknownable<number>;
  subject_detected: "yes" | "no" | "not_assessed";
  frames_checked: Unknownable<number>;
  frames_checked_with_a_person: Unknownable<number>;
  frames_checked_with_several_people: Unknownable<number>;
  body_regions: unknown;
  body_regions_note?: string;
  resolution_as_read: { width_px: Unknownable<number> | null; height_px: Unknownable<number> | null };
  nominal_frame_rate_as_read: Unknownable<number> | null;
  cut_offs: Record<string, unknown> | null;
}

export interface RecordingView {
  recording_id: string;
  session_id: string;
  original_filename: string;
  created_by: string;
  created_at: string;
  upload: { state: "received"; reason: null };
  review_possible: "not_assessed" | "yes" | "no";
  original: { sha256: string; size_bytes: number; read_only: boolean };
  metadata: Record<string, unknown>;
  relationship: "unknown";
  relationship_statement: string | null;
  intake: {
    state: "not_assessed" | "complete" | "failed";
    people_detected: "not_assessed" | "none" | "one" | "several";
    subject_choice_needed?: boolean;
    frames_with_several_people_indices?: number[];
    scope_note?: string | null;
    failure_reason?: string | null;
    subject: SubjectChoice | null;
    checked_at?: string;
  };
  quality: Quality | null;
  level_reached: "not_assessed" | "basic" | "stored_only";
  level_reason: string | null;
  spatial_status: string;
  timing_status: string;
  latest_pose_run_id: string | null;
}

export interface PeopleOnFrame {
  frame_index: number;
  people: { person_index: number; box_px: { x0: number; y0: number; x1: number; y1: number } }[];
  scope_note: string | null;
  note?: string;
}

async function upload(sessionId: string, files: File[]) {
  const form = new FormData();
  for (const f of files) form.append("files", f, f.name);
  let res: Response;
  try {
    res = await fetch(`/api/sessions/${sessionId}/recordings`, { method: "POST", body: form });
  } catch {
    throw new ApiProblem(0, "network", FALLBACK_MESSAGE);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new ApiProblem(res.status, String(detail?.code ?? "unknown"), typeof detail?.message === "string" ? detail.message : FALLBACK_MESSAGE);
  }
  return data as { recordings: UploadResult[]; note: string };
}

export const media = {
  upload,
  list: (sessionId: string) => call<{ recordings: RecordingView[]; note: string }>("GET", `/sessions/${sessionId}/recordings`),
  recording: (id: string) => call<RecordingView>("GET", `/recordings/${id}`),
  intake: (id: string) => call<RecordingView>("POST", `/recordings/${id}/intake`),
  people: (id: string, frameIndex: number) => call<PeopleOnFrame>("GET", `/recordings/${id}/people?frame_index=${frameIndex}`),
  frameUrl: (id: string, frameIndex: number) => `/api/recordings/${id}/frames/${frameIndex}`,
  chooseSubject: (id: string, frameIndex: number, personIndex: number) =>
    call<RecordingView>("POST", `/recordings/${id}/subject`, { frame_index: frameIndex, person_index: personIndex }),
};

// ---------- Area A: pose runs and pose files (MEDIA_POSE_API.md 3.3, schemas/pose_run.schema.json) ----------

export type StageState = "not_run" | "complete" | "failed";

export interface PoseRun {
  pose_run_id: string;
  recording_id: string;
  state: "queued" | "running" | "complete" | "failed" | "cancelled";
  frames_done: number;
  frames_total: Unknownable<number>;
  frames_total_source: string;
  stages: Record<"pose_2d" | "pose_3d_estimated", { state: StageState; reason: string | null }>;
  failure_reason: string | null;
  provenance: Record<string, unknown> | null;
  pose_file_available: boolean;
  created_by: string;
  created_at: string;
  finished_at: string | null;
}

export type LandmarkStatus = "seen" | "inferred" | "unavailable";
export type Region = "head" | "trunk" | "left_arm" | "right_arm" | "left_leg" | "right_leg";

// Display coordinates are null when the landmark is unavailable. `model_raw` is never drawn.
export interface Landmark2D {
  index: number;
  status: LandmarkStatus;
  x_px: number | null;
  y_px: number | null;
  raw_model_scores?: { visibility: number | null; presence: number | null };
}

export interface Landmark3D {
  index: number;
  status: LandmarkStatus;
  x: number | null;
  y: number | null;
  z: number | null;
}

export interface PoseFrame {
  frame_index: number;
  pts: number | null;
  pts_seconds: number | null;
  decoded: boolean;
  subject_detected: "yes" | "no" | "not_assessed";
  people_detected: number | null;
  landmarks_2d: Landmark2D[] | null;
  landmarks_3d_estimated: Landmark3D[] | null;
  region_status: Record<Region, LandmarkStatus>;
  failure_reason: string | null;
}

export interface PoseFile {
  schema_version: string;
  is_example: boolean;
  example_notice?: string;
  pose_run_id: string;
  recording_id: string;
  created_at: string;
  created_by: string;
  source: { original_sha256: string; original_filename: string };
  video: { width_px: number; height_px: number; frames_total: number; time_base: string; nominal_frame_rate: Unknownable<number> };
  provenance: Record<string, unknown>;
  status_rules: Record<string, unknown>;
  subject: SubjectChoice;
  coordinate_frames: Record<string, Record<string, unknown>>;
  landmark_names: string[];
  regions: Record<Region, number[]>;
  stages: PoseRun["stages"];
  frames: PoseFrame[];
}

export const pose = {
  process: (recordingId: string) => call<PoseRun>("POST", `/recordings/${recordingId}/process`),
  runs: (recordingId: string) => call<{ pose_runs: PoseRun[] }>("GET", `/recordings/${recordingId}/pose-runs`),
  run: (runId: string) => call<PoseRun>("GET", `/pose-runs/${runId}`),
  file: (runId: string) => call<PoseFile>("GET", `/pose-runs/${runId}/pose`),
  originalUrl: (recordingId: string) => `/api/recordings/${recordingId}/original`,
};

// ---------- Area B: observations and landmark moves (stage 8) ----------

export interface Observation {
  observation_id: string;
  session_id: string;
  recording_id: string;
  pose_run_id: string;
  frame_start: number;
  frame_end: number;
  pts_start: number | null;
  pts_seconds_start: number | null;
  pts_end: number | null;
  pts_seconds_end: number | null;
  region_status: {
    at_start: Partial<Record<Region, LandmarkStatus>>;
    frames_in_range: number;
    counts_by_region: Partial<Record<Region, Record<LandmarkStatus, number>>>;
    frames_without_athlete: number;
    frames_not_checked?: number;
  };
  notes: string;
  created_by: string;
  created_at: string;
}

export interface LandmarkMove {
  correction_id: string;
  pose_run_id: string;
  recording_id: string;
  frame_index: number;
  landmark_index: number;
  version: number;
  x_px: number;
  y_px: number;
  model: { x_px: number; y_px: number; status: LandmarkStatus };
  created_by: string;
  created_at: string;
}

export const review = {
  observations: (recordingId: string) => call<{ observations: Observation[] }>("GET", `/recordings/${recordingId}/observations`),
  saveObservation: (body: { pose_run_id: string; frame_start: number; frame_end: number | null; notes: string }) =>
    call<Observation>("POST", "/observations", body),
  moves: (runId: string) => call<{ corrections: LandmarkMove[] }>("GET", `/pose-runs/${runId}/corrections`),
  moveLandmark: (body: { pose_run_id: string; frame_index: number; landmark_index: number; x_px: number; y_px: number }) =>
    call<LandmarkMove>("POST", "/corrections", body),
};

// ---------- Area B: comparison (stage 10) ----------

export interface DifferenceRow {
  aspect: string;
  a: string | number;
  b: string | number;
  comparison: "same" | "differs" | "unknown" | "not compared";
}

export interface ComparisonView {
  comparison_id: string | null;
  participant_id: string;
  observation_a: Observation;
  observation_b: Observation;
  comparability: "not_established";
  comparability_statement: string;
  differences: DifferenceRow[];
  limitations: string;
  notes: string;
  created_by: string;
  created_at: string | null;
}

export const compare = {
  preview: (a: string, b: string) => call<ComparisonView>("GET", `/comparisons/preview?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`),
  save: (body: { observation_a: string; observation_b: string; notes: string }) => call<ComparisonView>("POST", "/comparisons", body),
  get: (id: string) => call<ComparisonView>("GET", `/comparisons/${id}`),
  forParticipant: (pid: string) => call<{ comparisons: ComparisonView[] }>("GET", `/participants/${pid}/comparisons`),
  observationsForParticipant: (pid: string) => call<{ observations: Observation[] }>("GET", `/participants/${pid}/observations`),
  observation: (id: string) => call<Observation & { participant_id: string }>("GET", `/observations/${id}`),
  /** Every observation of the athlete the given observation belongs to. */
  observationsForFirst: async (id: string) => {
    const first = await compare.observation(id);
    return (await compare.observationsForParticipant(first.participant_id)).observations;
  },
};

// ---------- Area B: export (stage 12) ----------

export interface ExportEntry {
  export_id: string;
  filename: string;
  include_originals: boolean;
  record_sha256: string;
  files: string[];
  created_by: string;
  created_at: string;
}

/** Downloads the session record zip. Errors use the shared shape. */
async function exportSession(sessionId: string, includeOriginals: boolean): Promise<{ blob: Blob; filename: string }> {
  let res: Response;
  try {
    res = await fetch(`/api/sessions/${sessionId}/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ include_originals: includeOriginals }),
    });
  } catch {
    throw new ApiProblem(0, "network", FALLBACK_MESSAGE);
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    const detail = data?.detail;
    throw new ApiProblem(res.status, String(detail?.code ?? "unknown"), typeof detail?.message === "string" ? detail.message : FALLBACK_MESSAGE);
  }
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "posture-lab-session.zip";
  return { blob: await res.blob(), filename };
}

export const exporting = {
  run: exportSession,
  list: (sessionId: string) => call<{ exports: ExportEntry[] }>("GET", `/sessions/${sessionId}/exports`),
};

// ---------- Area B: downloaded copies after a withdrawal ----------

export interface CopyToDelete {
  filename: string;
  exported_at: string;
  exported_by: string;
  include_originals: boolean;
}

export interface CopiesToDelete {
  withdrawals: { withdrawal_id: string; withdrawn_at: string | null; copies: CopyToDelete[] }[];
  message: string;
  confirm_note: string;
}
