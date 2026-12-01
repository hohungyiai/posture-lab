// A fake /api for screen tests. Each test registers the responses it needs.
import { vi } from "vitest";

type Reply = { status?: number; json: unknown };
type Handler = (body: any) => Reply | Promise<Reply>;

export function fakeApi(routes: Record<string, Handler | unknown>) {
  const calls: { method: string; path: string; body: any }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const method = (init?.method ?? "GET").toUpperCase();
    const path = String(input).replace(/^\/api/, "");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, path, body });
    const route = routes[`${method} ${path}`];
    if (route === undefined) {
      return new Response(JSON.stringify({ detail: { code: "not_found", message: `No fake for ${method} ${path}` } }), {
        status: 404,
      });
    }
    // A route is a handler, an explicit {status?, json} reply, or a plain JSON body.
    const out =
      typeof route === "function"
        ? await (route as Handler)(body)
        : route && typeof route === "object" && "json" in route
          ? (route as { status?: number; json: unknown })
          : { json: route };
    return new Response(JSON.stringify(out.json), { status: out.status ?? 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls };
}

export const ACTIVE_STATUS = "Asserted by coach, not yet confirmed by athlete";

export function participant(overrides: Record<string, unknown> = {}) {
  return {
    id: "p1",
    pseudonym: "ATH-01",
    adult_attested: "not_asked",
    consent_status: "No consent asserted yet",
    consent: null,
    permissions: {
      record: { allowed: false, message: 'Blocked: no consent has been asserted for this athlete, so "record" is not covered.' },
      process: { allowed: false, message: 'Blocked: no consent has been asserted for this athlete, so "process" is not covered.' },
      retain: { allowed: false, message: 'Blocked: no consent has been asserted for this athlete, so "retain" is not covered.' },
      export: { allowed: false, message: 'Blocked: no consent has been asserted for this athlete, so "export" is not covered.' },
    },
    created_by: "coach",
    created_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export const CONSENT_FORM = {
  adult_question: "Is the athlete 18 or over?",
  scopes: [
    { key: "record", label: "store recordings" },
    { key: "process", label: "run pose tracking" },
    { key: "retain", label: "keep data after the session" },
    { key: "export", label: "export the session record" },
  ],
  status_wording: ACTIVE_STATUS,
};

export const SESSION_OPTIONS = {
  entry_routes: [
    { key: "existing_footage", available: true },
    { key: "guided_capture", available: false, message: "Guided capture is not available yet. Only existing footage can be used." },
  ],
  aims: ["basic", "enhanced", "research"],
  aim_help: "The aim is a goal. The evidence check decides which level each recording reaches.",
  date_sources: ["entered", "file_metadata", "unknown"],
};
