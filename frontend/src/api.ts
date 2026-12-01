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
