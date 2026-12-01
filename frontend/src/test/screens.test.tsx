import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ACTIVE_STATUS, CONSENT_FORM, SESSION_OPTIONS, fakeApi, participant } from "./fakeApi";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

const NO_COPIES = { withdrawals: [], message: "", confirm_note: "" };

const HOME_EMPTY = {
  retention: { retention_days: null, retention_message: "No retention period is set. Choose one in settings. There is no built-in default.", flags: [] },
  participants: [],
};

describe("Home (W.3, 1.1)", () => {
  it("says when no retention period is set", async () => {
    fakeApi({ "GET /home": HOME_EMPTY, "GET /withdrawals/copies-to-delete": NO_COPIES });
    renderAt("/");
    expect(await screen.findByText(/There is no built-in default/)).toBeInTheDocument();
  });

  it("lists pending deletions and past-retention records, not just a count", async () => {
    fakeApi({
      "GET /withdrawals/copies-to-delete": NO_COPIES,
      "GET /home": {
        retention: {
          retention_days: 30,
          retention_message: null,
          flags: [
            { kind: "deletion_pending", participant_id: "gone", message: "An athlete withdrew and deleting their data has not finished." },
            { kind: "past_retention", participant_id: "p1", session_id: "s1", message: "Stored longer than the retention period (30 days) set in settings." },
          ],
        },
        participants: [participant()],
      },
    });
    renderAt("/");
    expect(await screen.findByText(/deleting their data has not finished/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try deleting again" })).toBeInTheDocument();
    const flags = screen.getByRole("list", { name: "Records flagged for retention" });
    expect(within(flags).getByText(/Stored longer than the retention period/)).toBeInTheDocument();
  });

  it("lists downloaded copies to delete after a withdrawal and records the confirmation", async () => {
    let confirmed = false;
    const waiting = {
      withdrawals: [
        {
          withdrawal_id: "w1",
          withdrawn_at: "2026-12-01T22:00:00Z",
          copies: [
            { filename: "posture-lab-session-abcd1234-20261201T150000Z.zip", exported_at: "2026-12-01T15:00:00Z", exported_by: "coach-1", include_originals: true },
          ],
        },
      ],
      message: "An athlete has withdrawn. Their records in the app are deleted, but these exports were downloaded earlier.",
      confirm_note: "Confirming records who confirmed and when. The app cannot check that the files are gone.",
    };
    const { calls } = fakeApi({
      "GET /home": HOME_EMPTY,
      "GET /withdrawals/copies-to-delete": () => ({ json: confirmed ? NO_COPIES : waiting }),
      "POST /withdrawals/w1/copies-deleted": () => {
        confirmed = true;
        return { json: { confirmed: 1, confirmed_by: "coach-1" } };
      },
    });
    renderAt("/");
    const box = await screen.findByTestId("copies-to-delete");
    expect(box).toHaveTextContent("posture-lab-session-abcd1234-20261201T150000Z.zip");
    expect(box).toHaveTextContent("with original videos");
    expect(box).toHaveTextContent("The app cannot check that the files are gone.");
    await userEvent.click(within(box).getByRole("button", { name: "I have deleted these copies" }));
    expect(calls.some((c) => c.method === "POST" && c.path === "/withdrawals/w1/copies-deleted")).toBe(true);
    await vi.waitFor(() => expect(screen.queryByTestId("copies-to-delete")).toBeNull());
  });

  it("creates a profile with only a pseudonymous ID", async () => {
    const { calls } = fakeApi({
      "GET /home": HOME_EMPTY,
      "GET /withdrawals/copies-to-delete": NO_COPIES,
      "POST /participants": { status: 201, json: participant({ id: "new1" }) },
      "GET /participants/new1": participant({ id: "new1" }),
      "GET /participants/new1/sessions": [],
    });
    renderAt("/");
    await userEvent.type(await screen.findByLabelText(/Pseudonymous ID/), "ATH-01");
    await userEvent.click(screen.getByRole("button", { name: "Add athlete profile" }));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ pseudonym: "ATH-01" });
    expect(await screen.findByRole("heading", { name: "Athlete ATH-01" })).toBeInTheDocument();
  });
});

describe("Consent (stage 1)", () => {
  function athleteRoutes(p = participant(), extra: Record<string, unknown> = {}) {
    return fakeApi({
      "GET /participants/p1": p,
      "GET /participants/p1/sessions": [],
      "GET /participants/p1/comparisons": { comparisons: [] },
      "GET /consent/form": CONSENT_FORM,
      ...extra,
    });
  }

  it("asks the 18-or-over question and refuses to send without an answer (1.2)", async () => {
    const { calls } = athleteRoutes();
    renderAt("/athletes/p1");
    await userEvent.click(await screen.findByRole("button", { name: "Assert consent" }));
    expect(await screen.findByText("Is the athlete 18 or over?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Save consent/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Answer whether the athlete is 18 or over.");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows the server's reason when the athlete is not confirmed as an adult (1.2)", async () => {
    const reason =
      'Consent was not saved. Coach-asserted consent is only allowed for athletes confirmed as 18 or over, and the answer given was "unsure". The profile is kept, and processing stays blocked for this athlete.';
    athleteRoutes(participant(), {
      "POST /participants/p1/consent": { status: 422, json: { detail: { code: "not_adult", message: reason } } },
    });
    renderAt("/athletes/p1");
    await userEvent.click(await screen.findByRole("button", { name: "Assert consent" }));
    await userEvent.click(await screen.findByLabelText("Not sure"));
    await userEvent.click(screen.getByRole("button", { name: /Save consent/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("only allowed for athletes confirmed as 18 or over");
  });

  it("sends the four scopes separately (1.3) and shows the notice with the code once (1.6)", async () => {
    const saved = participant({
      adult_attested: "yes",
      consent_status: ACTIVE_STATUS,
      consent: {
        id: "c1", version: 1, basis: "coach_asserted", asserted_by: "coach", asserted_at: "2026-12-01T09:05:00Z",
        scopes: { record: true, process: true, retain: false, export: false }, basis_note: "club form",
        adult_attested: "yes", athlete_confirmed: false, status: "active",
      },
    });
    const { calls } = athleteRoutes(participant(), {
      "POST /participants/p1/consent": {
        status: 201,
        json: { participant: saved, withdrawal_code: "ABCD-EFGH-JKMN-PQRS", notice: "Posture Lab notice\nEnter this code: ABCD-EFGH-JKMN-PQRS" },
      },
    });
    renderAt("/athletes/p1");
    await userEvent.click(await screen.findByRole("button", { name: "Assert consent" }));
    await userEvent.click(await screen.findByLabelText("Yes"));
    await userEvent.click(screen.getByLabelText("store recordings"));
    await userEvent.click(screen.getByLabelText("run pose tracking"));
    await userEvent.type(screen.getByLabelText(/How you know/), "club form");
    await userEvent.click(screen.getByRole("button", { name: /Save consent/ }));

    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({
      adult_attested: "yes", basis_note: "club form", record: true, process: true, retain: false, export: false,
    });
    expect(post?.body).not.toHaveProperty("athlete_confirmed");
    expect(await screen.findByTestId("notice-text")).toHaveTextContent("ABCD-EFGH-JKMN-PQRS");
    expect(screen.getByRole("button", { name: "Print notice" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /I have given the notice/ }));
    expect(screen.queryByText("ABCD-EFGH-JKMN-PQRS")).not.toBeInTheDocument();
  });

  it("shows status in the required words and names each blocked scope (1.3, 1.4)", async () => {
    athleteRoutes(
      participant({
        adult_attested: "yes",
        consent_status: ACTIVE_STATUS,
        consent: {
          id: "c1", version: 2, basis: "coach_asserted", asserted_by: "coach", asserted_at: "2026-12-01T09:05:00Z",
          scopes: { record: true, process: false, retain: true, export: true }, basis_note: "",
          adult_attested: "yes", athlete_confirmed: false, status: "active",
        },
        permissions: {
          record: { allowed: true, message: null },
          process: { allowed: false, message: 'Blocked: the consent asserted for this athlete does not include "process" (run pose tracking).' },
          retain: { allowed: true, message: null },
          export: { allowed: true, message: null },
        },
      }),
    );
    renderAt("/athletes/p1");
    expect(await screen.findByTestId("consent-status")).toHaveTextContent(ACTIVE_STATUS);
    expect(screen.queryByText(/\bconsented\b/i)).not.toBeInTheDocument();
    expect(screen.getByTestId("scope-process")).toHaveTextContent('does not include "process"');
    expect(screen.getByTestId("scope-record")).toHaveTextContent("covered");
  });
});

describe("Session (stage 2)", () => {
  function routes(extra: Record<string, unknown> = {}) {
    return fakeApi({
      "GET /participants/p1": participant(),
      "GET /participants/p1/sessions": [],
      "GET /participants/p1/comparisons": { comparisons: [] },
      "GET /sessions/options": SESSION_OPTIONS,
      ...extra,
    });
  }

  it("offers only existing footage, with guided capture marked not available (2.3)", async () => {
    routes();
    renderAt("/athletes/p1");
    await userEvent.click(await screen.findByRole("button", { name: "New session" }));
    expect(await screen.findByLabelText(/Analyse existing footage/)).toBeEnabled();
    const guided = screen.getByLabelText(/Guided capture/);
    expect(guided).toBeDisabled();
    expect(screen.getByText(/not available yet/)).toBeInTheDocument();
  });

  it("keeps an unknown date unknown and explains the aim (2.2, 2.4)", async () => {
    const { calls } = routes({
      "POST /sessions": (body: any) => ({
        status: 201,
        json: { id: "s1", ...body, session_date: "unknown", entry_route: "existing_footage", highest_level_possible: "basic", level_reason: null, created_by: "coach", created_at: "" },
      }),
    });
    renderAt("/athletes/p1");
    await userEvent.click(await screen.findByRole("button", { name: "New session" }));
    expect(await screen.findByTestId("aim-help")).toHaveTextContent("The aim is a goal. The evidence check decides");
    expect(screen.getByLabelText("Unknown")).toBeChecked();
    expect(screen.queryByLabelText("Date")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Create session" }));
    const post = calls.find((c) => c.method === "POST" && c.path === "/sessions");
    expect(post?.body.session_date).toBeNull();
    expect(post?.body.date_source).toBe("unknown");
  });
});

describe("Withdrawal page (W.1)", () => {
  it("works from the code alone and shows no coach navigation", async () => {
    const { calls } = fakeApi({
      "POST /withdraw": { json: { deleted: true, message: "Your withdrawal is recorded." } },
    });
    renderAt("/withdraw");
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Withdrawal code"), "abcd-efgh-jkmn-pqrs");
    await userEvent.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Your withdrawal is recorded.");
    // The page reachable without signing in makes exactly one request: no reads of participant, session or coach data.
    expect(calls).toEqual([{ method: "POST", path: "/withdraw", body: { code: "abcd-efgh-jkmn-pqrs" } }]);
  });

  it("shows the server's message for an unknown code", async () => {
    fakeApi({
      "POST /withdraw": { status: 404, json: { detail: { code: "code_not_recognised", message: "That code was not recognised." } } },
    });
    renderAt("/withdraw");
    await userEvent.type(screen.getByLabelText("Withdrawal code"), "WXYZ-WXYZ");
    await userEvent.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That code was not recognised.");
  });
});
