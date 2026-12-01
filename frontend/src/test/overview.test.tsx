import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import EXAMPLE_FILE from "../../../fixtures/examples/pose_run.example.json";
import { fakeApi, participant } from "./fakeApi";

const EXAMPLE = EXAMPLE_FILE as any;
afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const SESSION = {
  id: "s1", participant_id: "p1", session_date: "2026-11-02", date_source: "entered", notes: "",
  entry_route: "existing_footage", stated_aim: "basic", highest_level_possible: "basic", level_reason: null, created_by: "coach", created_at: "",
};

function recording(id: string, overrides: Record<string, unknown> = {}) {
  return {
    recording_id: id, session_id: "s1", original_filename: `${id}.mp4`, created_by: "coach", created_at: "",
    upload: { state: "received", reason: null }, review_possible: "yes",
    original: { sha256: "a".repeat(64), size_bytes: 1, read_only: true }, metadata: {},
    relationship: "unknown", relationship_statement: null,
    intake: { state: "complete", people_detected: "one", subject: { selection: "single_person_detected" } },
    quality: null, level_reached: "basic", level_reason: null, spatial_status: "", timing_status: "", latest_pose_run_id: null,
    ...overrides,
  };
}

function run(id: string, overrides: Record<string, unknown> = {}) {
  return {
    pose_run_id: id, recording_id: "rec_1", state: "complete", frames_done: 4, frames_total: 4, frames_total_source: "decoded_count",
    stages: EXAMPLE.stages, failure_reason: null, provenance: EXAMPLE.provenance, pose_file_available: true,
    created_by: "coach", created_at: "2026-12-01T10:00:00Z", finished_at: null, ...overrides,
  };
}

function observation(id: string, overrides: Record<string, unknown> = {}) {
  return {
    observation_id: id, session_id: "s1", recording_id: "rec_1", pose_run_id: "run_1",
    frame_start: 1, frame_end: 1, pts_start: 1001, pts_seconds_start: 0.033367, pts_end: 1001, pts_seconds_end: 0.033367,
    region_status: { at_start: EXAMPLE.frames[1].region_status, frames_in_range: 1, counts_by_region: {}, frames_without_athlete: 0, frames_not_checked: 0 },
    notes: "", created_by: "coach-1", created_at: "2026-12-01T11:00:00Z", ...overrides,
  };
}

const OVERVIEW_BASE = {
  "GET /participants/p1": participant(),
  "GET /sessions/s1/exports": { exports: [] },
};

const NOTE = "Each file is reviewed on its own. Relationships between files are unknown.";

describe("Session overview (stage 11)", () => {
  it("lists every recording with level, processing, failures and observations, and no score (11.1 to 11.4)", async () => {
    fakeApi({
      ...OVERVIEW_BASE,
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": {
        recordings: [
          recording("rec_1"),
          recording("rec_2", { level_reached: "stored_only", review_possible: "no", level_reason: "No person was found on any checked frame." }),
          recording("rec_3"),
        ],
        note: NOTE,
      },
      "GET /recordings/rec_1/pose-runs": { pose_runs: [run("run_0", { state: "failed", pose_file_available: false, failure_reason: "Part of the video could not be decoded, so processing stopped. The original is kept." }), run("run_1")] },
      "GET /recordings/rec_1/observations": {
        observations: [
          observation("o1", { notes: "Left arm raised to the side." }),
          observation("o2", { frame_start: 0, frame_end: 3, region_status: { at_start: { head: "seen" }, frames_in_range: 4, counts_by_region: {}, frames_without_athlete: 1, frames_not_checked: 1 } }),
        ],
      },
      "GET /recordings/rec_2/pose-runs": { pose_runs: [] },
      "GET /recordings/rec_2/observations": { observations: [] },
      "GET /recordings/rec_3/pose-runs": {
        status: 403,
        json: { detail: { code: "consent_scope_missing", missing_scope: "record", reason: "withdrawn", message: "The athlete has withdrawn. Nothing more can be stored, processed, reviewed or exported." } },
      },
      "GET /recordings/rec_3/observations": { observations: [] },
    });
    renderAt("/sessions/s1/overview");
    const cards = await screen.findAllByTestId("overview-recording");
    expect(cards).toHaveLength(3);

    const [one, two, three] = cards;
    // The cell exists while it still says "Reading…", so wait for its content, not just the element.
    await waitFor(() => expect(within(one).getByTestId("ov-processing")).toHaveTextContent("Processed"));
    expect(within(one).getByTestId("ov-runs")).toHaveTextContent("Failed. Part of the video could not be decoded");
    const obs = await within(one).findByTestId("ov-observations");
    expect(obs).toHaveTextContent("Frame 1, 0.033 s");
    expect(obs).toHaveTextContent("Left arm raised to the side.");
    expect(obs).toHaveTextContent("inferred");
    expect(obs).toHaveTextContent("unavailable");
    // A region with no recorded status says so; it is not filled in (11.3).
    expect(within(obs).getAllByText("missing").length).toBeGreaterThan(0);
    expect(obs).toHaveTextContent("Over 4 frames: athlete not found on 1, not checked on 1.");

    expect(within(two).getByTestId("ov-level")).toHaveTextContent("Stored only. No person was found on any checked frame.");
    await waitFor(() => expect(within(two).getByTestId("ov-processing")).toHaveTextContent("Not processed"));
    // A restricted item is listed with its reason, not hidden (11.2).
    await waitFor(() => expect(within(three).getByTestId("ov-processing")).toHaveTextContent("Restricted. The athlete has withdrawn."));

    const page = document.body.textContent ?? "";
    expect(page.match(/.{20}(%|score|grade|rank).{20}/i)?.[0] ?? null).toBeNull();
  });

  it("labels only a consent refusal as Restricted; other failures say they could not be read", async () => {
    fakeApi({
      ...OVERVIEW_BASE,
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [recording("rec_1")], note: NOTE },
      "GET /recordings/rec_1/pose-runs": { status: 500, json: { detail: { code: "internal", message: "The server could not read the runs." } } },
      "GET /recordings/rec_1/observations": {
        status: 403,
        json: { detail: { code: "consent_scope_missing", missing_scope: "record", reason: "scope_not_covered", message: 'Blocked: "record" is not covered.' } },
      },
    });
    renderAt("/sessions/s1/overview");
    const runs = await screen.findByTestId("ov-runs-problem");
    expect(runs).toHaveTextContent("Could not be read. The server could not read the runs.");
    expect(runs).not.toHaveTextContent("Restricted");
    expect(await screen.findByTestId("ov-obs-problem")).toHaveTextContent('Restricted. Blocked: "record" is not covered.');
  });

  it("places two chosen observations side by side", async () => {
    fakeApi({
      ...OVERVIEW_BASE,
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [recording("rec_1")], note: NOTE },
      "GET /recordings/rec_1/pose-runs": { pose_runs: [run("run_1")] },
      "GET /recordings/rec_1/observations": { observations: [observation("o1"), observation("o2", { frame_start: 2, frame_end: 2 })] },
      "GET /comparisons/preview?a=o1&b=o2": { status: 403, json: { detail: { code: "x", message: "stop here" } } },
    });
    renderAt("/sessions/s1/overview");
    await screen.findByTestId("ov-observations");
    await userEvent.click(screen.getByRole("checkbox", { name: /Choose Frame 1/ }));
    expect(screen.getByText(/Choose one more/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /Choose Frame 2/ }));
    await userEvent.click(screen.getByRole("button", { name: "Place the two chosen side by side" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("stop here");
  });
});

const PREVIEW = {
  comparison_id: null,
  participant_id: "p1",
  observation_a: observation("o1", { notes: "Arms by the sides." }),
  observation_b: observation("o2", { session_id: "s2", recording_id: "rec_2", pose_run_id: "run_2", frame_start: 0, frame_end: 0, pts_seconds_start: 0 }),
  comparability: "not_established",
  comparability_statement:
    "Comparability has not been established. Prototype 1 has no rules for when two observations can be compared, so no difference between them is calculated or shown.",
  differences: [
    { aspect: "Recording", a: "rec_1.mp4 (rec_1)", b: "rec_2.mp4 (rec_2)", comparison: "differs" },
    { aspect: "Session date", a: "2026-11-02", b: "unknown", comparison: "unknown" },
    { aspect: "Device", a: "unknown", b: "unknown", comparison: "unknown" },
    { aspect: "Resolution as read", a: "1280 × 720", b: "1280 × 720", comparison: "same" },
    { aspect: "Viewpoint", a: "unknown", b: "unknown", comparison: "unknown" },
  ],
  limitations: "Shown side by side only. The two observations are not aligned, overlaid or combined, and no numeric difference is given.",
  notes: "",
  created_by: "",
  created_at: null,
};

describe("Comparison (stage 10)", () => {
  function routes(extra: Record<string, unknown> = {}) {
    return {
      "GET /comparisons/preview?a=o1&b=o2": PREVIEW,
      "GET /pose-runs/run_1/pose": EXAMPLE,
      "GET /pose-runs/run_2/pose": { ...EXAMPLE, is_example: false },
      ...extra,
    };
  }

  it("shows each observation in its own box, what differs, and that comparability is not established (10.1 to 10.3)", async () => {
    fakeApi(routes());
    renderAt("/compare?a=o1&b=o2");
    expect(await screen.findByTestId("comparability")).toHaveTextContent("Comparability has not been established.");
    const boxA = screen.getByTestId("box-A");
    const boxB = screen.getByTestId("box-B");
    expect(boxA).toHaveTextContent("A: Frame 1, 0.033 s");
    expect(boxB).toHaveTextContent("B: Frame 0, 0.000 s");
    // Each frame is drawn in its own box; nothing is overlaid across the two.
    expect(await within(boxA).findByTestId("skeleton-A")).toBeInTheDocument();
    expect(await within(boxB).findByTestId("skeleton-B")).toBeInTheDocument();
    expect(within(boxA).queryByTestId("skeleton-B")).toBeNull();
    const img = within(boxA).getByRole("img", { name: "Frame 1 of the original video" });
    expect(img).toHaveAttribute("src", "/api/recordings/rec_1/frames/1");
    // Frame images need "process" consent; if refused, the skeleton stays on a blank frame.
    fireEvent.error(img);
    expect(within(boxA).getByTestId("no-image-A")).toBeInTheDocument();
    expect(within(boxA).getByTestId("skeleton-A")).toBeInTheDocument();

    const table = screen.getByTestId("differences");
    expect(within(table).getByRole("row", { name: /Session date 2026-11-02 unknown Unknown/ })).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /Viewpoint unknown unknown Unknown/ })).toBeInTheDocument();
    expect(screen.getByTestId("limitations")).toHaveTextContent("no numeric difference");
    expect(document.body.textContent).not.toMatch(/%|°|score|change of|delta/i);
  });

  it("saves with notes and shows the saved comparison (10.4)", async () => {
    const saved = { ...PREVIEW, comparison_id: "c1", notes: "Arms by the sides in A; left arm raised in B.", created_by: "coach-1", created_at: "2026-12-01T12:00:00Z" };
    const { calls } = fakeApi(routes({ "POST /comparisons": { status: 201, json: saved }, "GET /comparisons/c1": saved }));
    renderAt("/compare?a=o1&b=o2");
    await screen.findByTestId("comparability");
    await userEvent.type(screen.getByLabelText("Notes"), "Arms by the sides in A; left arm raised in B.");
    await userEvent.click(screen.getByRole("button", { name: "Save comparison" }));
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ observation_a: "o1", observation_b: "o2", notes: "Arms by the sides in A; left arm raised in B." });
    expect(await screen.findByRole("heading", { name: "Saved comparison" })).toBeInTheDocument();
    expect(screen.getByText(/Comparability recorded as not established/)).toBeInTheDocument();
  });

  it("lets the coach pick the second observation from any session of the athlete", async () => {
    fakeApi({
      "GET /observations/o1": { ...observation("o1"), participant_id: "p1" },
      "GET /participants/p1/observations": { observations: [observation("o1"), observation("o9", { session_id: "s2", frame_start: 3, frame_end: 3, pts_seconds_start: 0.1001 })] },
      ...routes({ "GET /comparisons/preview?a=o1&b=o9": { ...PREVIEW, observation_b: observation("o9", { frame_start: 3, frame_end: 3 }) } }),
    });
    renderAt("/compare?a=o1");
    const list = await screen.findByTestId("pick-second");
    expect(within(list).getAllByRole("button")).toHaveLength(1);
    await userEvent.click(within(list).getByRole("button", { name: /Frame 3/ }));
    expect(await screen.findByTestId("comparability")).toBeInTheDocument();
  });
});

const EXPORT_ALLOWED = participant({
  permissions: {
    record: { allowed: true, message: null },
    process: { allowed: true, message: null },
    retain: { allowed: true, message: null },
    export: { allowed: true, message: null },
  },
});

describe("Export (stage 12)", () => {
  function routes(extra: Record<string, unknown> = {}) {
    return {
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [], note: NOTE },
      "GET /sessions/s1/exports": { exports: [] },
      ...extra,
    };
  }

  it("is blocked, naming the export scope, when consent does not cover it (12.2)", async () => {
    fakeApi(routes({ "GET /participants/p1": participant() }));
    renderAt("/sessions/s1/overview");
    expect(await screen.findByTestId("export-blocked")).toHaveTextContent('"export" is not covered');
    expect(screen.getByRole("button", { name: "Export session record" })).toBeDisabled();
  });

  it("leaves original videos out unless chosen, and lists the export afterwards (12.5, 12.6)", async () => {
    const entry = {
      export_id: "x1", filename: "posture-lab-session-s1-20261201T150000Z.zip", include_originals: true, record_sha256: "b".repeat(64), files: ["session_record.json"],
      created_by: "coach-1", created_at: "2026-12-01T15:00:00Z",
    };
    let exported = false;
    const { calls } = fakeApi(
      routes({
        "GET /participants/p1": EXPORT_ALLOWED,
        "POST /sessions/s1/export": () => {
          exported = true;
          return { json: {} };
        },
        "GET /sessions/s1/exports": () => ({ json: { exports: exported ? [entry] : [] } }),
      }),
    );
    renderAt("/sessions/s1/overview");
    const box = await screen.findByRole("checkbox", { name: "Also include the original videos" });
    expect(box).not.toBeChecked();
    await userEvent.click(box);
    const button = screen.getByRole("button", { name: "Export session record" });
    await vi.waitFor(() => expect(button).toBeEnabled());
    // jsdom cannot follow a download link, so the click on it is caught here.
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    await userEvent.click(button);
    expect(await screen.findByText(/Saved as posture-lab-session.zip/)).toBeInTheDocument();
    expect(download).toHaveBeenCalledTimes(1);
    download.mockRestore();
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ include_originals: true });
    expect(await screen.findByTestId("export-history")).toHaveTextContent("with original videos");
  });

  it("shows the server's reason when the export is refused", async () => {
    fakeApi(
      routes({
        "GET /participants/p1": EXPORT_ALLOWED,
        "POST /sessions/s1/export": { status: 403, json: { detail: { code: "consent_scope_missing", message: "The athlete has withdrawn." } } },
      }),
    );
    renderAt("/sessions/s1/overview");
    const button = await screen.findByRole("button", { name: "Export session record" });
    await vi.waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("The athlete has withdrawn.");
  });
});
