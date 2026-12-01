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
