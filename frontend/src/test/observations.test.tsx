import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import EXAMPLE_FILE from "../../../fixtures/examples/pose_run.example.json";
import { fakeApi } from "./fakeApi";

const EXAMPLE = EXAMPLE_FILE as any;
afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const RECORDING = {
  recording_id: "rec_1", session_id: "s1", original_filename: "clip1.mp4", created_by: "coach", created_at: "",
  upload: { state: "received", reason: null }, review_possible: "yes",
  original: { sha256: "a".repeat(64), size_bytes: 1, read_only: true }, metadata: {},
  relationship: "unknown", relationship_statement: null,
  intake: { state: "complete", people_detected: "one", subject: { selection: "single_person_detected" } },
  quality: null, level_reached: "basic", level_reason: null, spatial_status: "", timing_status: "", latest_pose_run_id: null,
};

function run(id: string, created_at = "2026-12-01T10:00:00Z") {
  return {
    pose_run_id: id, recording_id: "rec_1", state: "complete", frames_done: 4, frames_total: 4, frames_total_source: "decoded_count",
    stages: EXAMPLE.stages, failure_reason: null, provenance: EXAMPLE.provenance, pose_file_available: true,
    created_by: "coach", created_at, finished_at: null,
  };
}

function observation(overrides: Record<string, unknown> = {}) {
  return {
    observation_id: "o1", session_id: "s1", recording_id: "rec_1", pose_run_id: "run_1",
    frame_start: 1, frame_end: 1, pts_start: 1001, pts_seconds_start: 0.033367, pts_end: 1001, pts_seconds_end: 0.033367,
    region_status: {
      at_start: EXAMPLE.frames[1].region_status, frames_in_range: 1, counts_by_region: {}, frames_without_athlete: 0,
    },
    notes: "Left arm raised to the side.", created_by: "coach-1", created_at: "2026-12-01T11:00:00Z",
    ...overrides,
  };
}

function move(overrides: Record<string, unknown> = {}) {
  return {
    correction_id: "c1", pose_run_id: "run_1", recording_id: "rec_1", frame_index: 1, landmark_index: 15, version: 1,
    x_px: 700, y_px: 400, model: { x_px: 742.4, y_px: 380, status: "inferred" },
    created_by: "coach-1", created_at: "2026-12-01T11:05:00Z", ...overrides,
  };
}

function routes(extra: Record<string, unknown> = {}) {
  return {
    "GET /recordings/rec_1": RECORDING,
    "GET /recordings/rec_1/pose-runs": { pose_runs: [run("run_1")] },
    "GET /pose-runs/run_1/pose": EXAMPLE,
    "GET /pose-runs/run_1/corrections": { corrections: [] },
    "GET /recordings/rec_1/observations": { observations: [] },
    ...extra,
  };
}

describe("Observations (8.1, 8.2, 8.6)", () => {
  it("saves the current frame with notes, and the saved one links back to its frame", async () => {
    const { calls } = fakeApi(
      routes({ "POST /observations": (body: any) => ({ status: 201, json: observation({ frame_start: body.frame_start, frame_end: body.frame_end ?? body.frame_start, notes: body.notes }) }) }),
    );
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    expect(await screen.findByText("No observations saved for this recording yet.")).toBeInTheDocument();
    expect(screen.getByText(/Describe what is shown, without judging it/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    expect(screen.getByTestId("obs-range")).toHaveTextContent("Covers frame 1.");
    await userEvent.type(screen.getByLabelText("Notes"), "Left arm raised to the side.");
    await userEvent.click(screen.getByRole("button", { name: "Save observation" }));

    const post = calls.find((c) => c.method === "POST" && c.path === "/observations")!;
    expect(post.body).toEqual({ pose_run_id: "run_1", frame_start: 1, frame_end: null, notes: "Left arm raised to the side." });
    const list = await screen.findByTestId("obs-list");
    expect(list).toHaveTextContent("Frame 1, 0.033 s");
    expect(list).toHaveTextContent("Left arm raised to the side.");
    expect(list).toHaveTextContent("At the start frame: Head seen, Trunk seen, Left arm inferred, Right arm seen, Left leg unavailable, Right leg seen.");

    // Go elsewhere, then back through the observation (8.2).
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 2 (");
    await userEvent.click(within(list).getByRole("button", { name: "Frame 1, 0.033 s" }));
    expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 1 (");
    expect((screen.getByTestId("original-video") as HTMLVideoElement).currentTime).toBeCloseTo(0.033367, 5);
  });

  it("saves a frame range chosen by the coach and refuses an end before the start", async () => {
    const { calls } = fakeApi(routes({ "POST /observations": { status: 201, json: observation({ frame_start: 0, frame_end: 3 }) } }));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("button", { name: "End at this frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Start at this frame" }));
    expect(screen.getByTestId("obs-range")).toHaveTextContent("The end frame 1 comes before the start frame 2.");
    expect(screen.getByRole("button", { name: "Save observation" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Previous frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Previous frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Start at this frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("button", { name: "End at this frame" }));
    expect(screen.getByTestId("obs-range")).toHaveTextContent("Covers frames 0 to 3.");
    await userEvent.click(screen.getByRole("button", { name: "Save observation" }));
    expect(calls.find((c) => c.method === "POST" && c.path === "/observations")!.body).toMatchObject({ frame_start: 0, frame_end: 3 });
  });

  it("opens an observation from another processing run on that run and frame", async () => {
    fakeApi(
      routes({
        "GET /recordings/rec_1/pose-runs": { pose_runs: [run("run_0", "2026-12-01T09:00:00Z"), run("run_1")] },
        "GET /pose-runs/run_0/pose": { ...EXAMPLE, pose_run_id: "run_0" },
        "GET /pose-runs/run_0/corrections": { corrections: [] },
        "GET /recordings/rec_1/observations": { observations: [observation({ pose_run_id: "run_0", frame_start: 2, frame_end: 2, pts_seconds_start: 0.066733 })] },
      }),
    );
    renderAt("/recordings/rec_1/review?run=run_1");
    const list = await screen.findByTestId("obs-list");
    expect(list).toHaveTextContent("(from another processing run)");
    await userEvent.click(within(list).getByRole("button", { name: /Frame 2/ }));
    expect(await screen.findByRole("combobox", { name: /Processing run/ })).toHaveValue("run_0");
    await vi.waitFor(() => expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 2 ("));
  });

  it("shows a consent block when saving is refused", async () => {
    fakeApi(
      routes({
        "POST /observations": {
          status: 403,
          json: { detail: { code: "consent_scope_missing", missing_scope: "process", reason: "scope_not_ticked", message: 'Blocked: the consent asserted for this athlete does not include "process" (run pose tracking).' } },
        },
      }),
    );
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await userEvent.click(screen.getByRole("button", { name: "Save observation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent('does not include "process"');
  });
});

describe("Moving a point (8.5)", () => {
  it("saves a new position as a version, draws it as moved, and keeps the model's output viewable", async () => {
    const { calls } = fakeApi(
      routes({ "POST /corrections": (body: any) => ({ status: 201, json: move({ x_px: body.x_px, y_px: body.y_px }) }) }),
    );
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));

    const select = screen.getByRole("combobox", { name: "Point to move" });
    // Unavailable points are not drawn, so they cannot be chosen.
    const options = within(select).getAllByRole("option").map((o) => o.textContent);
    expect(options).toContain("left wrist (inferred)");
    expect(options.some((o) => o?.startsWith("left knee"))).toBe(false);

    await userEvent.selectOptions(select, "15");
    expect(screen.getByRole("spinbutton", { name: "Across (x)" })).toHaveValue(742.4);
    await userEvent.clear(screen.getByRole("spinbutton", { name: "Across (x)" }));
    await userEvent.type(screen.getByRole("spinbutton", { name: "Across (x)" }), "700");
    await userEvent.clear(screen.getByRole("spinbutton", { name: "Down (y)" }));
    await userEvent.type(screen.getByRole("spinbutton", { name: "Down (y)" }), "400");
    await userEvent.click(screen.getByRole("button", { name: "Save new position" }));

    expect(calls.find((c) => c.method === "POST" && c.path === "/corrections")!.body).toEqual({
      pose_run_id: "run_1", frame_index: 1, landmark_index: 15, x_px: 700, y_px: 400,
    });
    const overlay = screen.getByTestId("overlay-2d");
    const moved = await vi.waitFor(() => {
      const el = overlay.querySelector('[data-index="15"]');
      expect(el).toHaveAttribute("data-moved", "true");
      return el!;
    });
    expect(moved.tagName.toLowerCase()).toBe("rect");
    // Lines to the moved point are drawn in the moved style, never the model's (left elbow 13 to left wrist 15).
    const toMoved = Array.from(overlay.querySelectorAll("line")).filter((l) => l.getAttribute("x2") === "700" || l.getAttribute("x1") === "700");
    expect(toMoved.length).toBeGreaterThan(0);
    for (const l of toMoved) expect(l).toHaveClass("bone-moved");
    expect(overlay.querySelectorAll("line.bone-moved")).toHaveLength(toMoved.length);
    expect(Number(moved.getAttribute("x")) + Number(moved.getAttribute("width")) / 2).toBeCloseTo(700, 5);
    expect(screen.getByTestId("moves-on-frame")).toHaveTextContent("left wrist, version 1: moved by coach-1");
    expect(screen.getByTestId("moves-on-frame")).toHaveTextContent("The model's output (inferred) is kept.");

    await userEvent.click(screen.getByRole("checkbox", { name: /Show the model's output only/ }));
    const back = screen.getByTestId("overlay-2d").querySelector('[data-index="15"]')!;
    expect(back.tagName.toLowerCase()).toBe("circle");
    expect(back).toHaveAttribute("cx", "742.4");
    expect(back).toHaveClass("point-inferred");
    expect(screen.getByTestId("overlay-2d").querySelectorAll("line.bone-moved")).toHaveLength(0);
  });

  it("shows moves saved earlier, latest version only, on their frame only", async () => {
    fakeApi(routes({ "GET /pose-runs/run_1/corrections": { corrections: [move(), move({ correction_id: "c2", version: 2, x_px: 710 })] } }));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await screen.findByText("No observations saved for this recording yet.");
    expect(screen.getByTestId("overlay-2d").querySelector('[data-moved="true"]')).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    const el = screen.getByTestId("overlay-2d").querySelector('[data-index="15"]')!;
    expect(Number(el.getAttribute("x")) + Number(el.getAttribute("width")) / 2).toBeCloseTo(710, 5);
    expect(screen.getByTestId("moves-on-frame").querySelectorAll("li")).toHaveLength(2);
  });

  it("offers nothing to move on a frame without drawn points", async () => {
    fakeApi(routes());
    renderAt("/recordings/rec_1/review?run=run_1&frame=2");
    await vi.waitFor(() => expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 2 ("));
    expect(screen.getByText("No points are drawn on this frame, so there is nothing to move.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Point to move" })).not.toBeInTheDocument();
  });
});
