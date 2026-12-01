import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { setPollIntervalForTests } from "../components/ProcessingPanel";
import { fakeApi } from "./fakeApi";

// Area A's example pose file (MEDIA_POSE_API.md, "Example data, not a result").
import EXAMPLE_FILE from "../../../fixtures/examples/pose_run.example.json";
const EXAMPLE = EXAMPLE_FILE as any;

beforeAll(() => setPollIntervalForTests(5));
afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const SESSION = {
  id: "s1", participant_id: "p1", session_date: "unknown", date_source: "unknown", notes: "",
  entry_route: "existing_footage", stated_aim: "basic", highest_level_possible: "basic", level_reason: null,
  created_by: "coach", created_at: "",
};

function recording(overrides: Record<string, unknown> = {}) {
  return {
    recording_id: "rec_1", session_id: "s1", original_filename: "clip1.mp4", created_by: "coach", created_at: "",
    upload: { state: "received", reason: null }, review_possible: "yes",
    original: { sha256: "a".repeat(64), size_bytes: 1234, read_only: true },
    metadata: { codec: "h264" }, relationship: "unknown", relationship_statement: null,
    intake: { state: "complete", people_detected: "one", subject: { selection: "single_person_detected" } },
    quality: null, level_reached: "basic", level_reason: null,
    spatial_status: "not required for this output", timing_status: "provided but unverified", latest_pose_run_id: null,
    ...overrides,
  };
}

function run(overrides: Record<string, unknown> = {}) {
  return {
    pose_run_id: "run_1", recording_id: "rec_1", state: "complete", frames_done: 4, frames_total: 4,
    frames_total_source: "decoded_count",
    stages: { pose_2d: { state: "complete", reason: null }, pose_3d_estimated: { state: "complete", reason: null } },
    failure_reason: null, provenance: EXAMPLE.provenance, pose_file_available: true,
    created_by: "coach", created_at: "2026-12-01T10:00:00Z", finished_at: "2026-12-01T10:01:00Z",
    ...overrides,
  };
}

const NOTE = "Each file is reviewed on its own. Relationships between files are unknown.";

function sessionRoutes(extra: Record<string, unknown>) {
  return {
    "GET /sessions/s1": SESSION,
    "GET /sessions/s1/recordings": { recordings: [recording()], note: NOTE },
    ...extra,
  };
}

describe("Processing (stage 7 screens)", () => {
  it("starts a run and shows progress from the server's frame counts only (7.1)", async () => {
    let reads = 0;
    // Each re-read waits until the test has checked the state before it, so the
    // poll cannot move the count on between two assertions.
    const gates: (() => void)[] = [];
    const nextRead = () => gates.shift()?.();
    const { calls } = fakeApi(
      sessionRoutes({
        "GET /recordings/rec_1/pose-runs": { pose_runs: [] },
        "POST /recordings/rec_1/process": { status: 202, json: run({ state: "running", frames_done: 3, frames_total: 10, pose_file_available: false }) },
        "GET /pose-runs/run_1": async () => {
          await new Promise<void>((resolve) => gates.push(resolve));
          reads += 1;
          return { json: reads < 2 ? run({ state: "running", frames_done: 7, frames_total: 10, pose_file_available: false }) : run({ frames_done: 10, frames_total: 10 }) };
        },
      }),
    );
    const release = async () => {
      await vi.waitFor(() => expect(gates.length).toBeGreaterThan(0));
      nextRead();
    };
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(await within(card).findByText("Not processed yet.")).toBeInTheDocument();
    await userEvent.click(within(card).getByRole("button", { name: "Process for review" }));

    expect(await within(card).findByText("3 of 10 frames processed")).toBeInTheDocument();
    expect(within(card).getByRole("progressbar", { name: "Frames processed" })).toHaveAttribute("value", "3");
    // No button to start another run while one is running.
    expect(within(card).queryByRole("button", { name: /Process/ })).not.toBeInTheDocument();

    await release();
    expect(await within(card).findByText("7 of 10 frames processed")).toBeInTheDocument();
    expect(within(card).getByRole("progressbar", { name: "Frames processed" })).toHaveAttribute("value", "7");
    await release();
    expect(await within(card).findByTestId("run-complete")).toHaveTextContent("Processed: 10 frames.");
    expect(within(card).getByRole("link", { name: "Open review" })).toHaveAttribute("href", "/recordings/rec_1/review?run=run_1");
    expect(calls.filter((c) => c.method === "POST" && c.path === "/recordings/rec_1/process")).toHaveLength(1);
  });

  it("shows a count, not a bar, when the total is not known", async () => {
    fakeApi(
      sessionRoutes({
        "GET /recordings/rec_1/pose-runs": { pose_runs: [run({ state: "running", frames_done: 12, frames_total: "unknown", pose_file_available: false })] },
        "GET /pose-runs/run_1": run({ state: "running", frames_done: 12, frames_total: "unknown", pose_file_available: false }),
      }),
    );
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(await within(card).findByTestId("progress")).toHaveTextContent("12 frames processed so far (total not known yet)");
    expect(within(card).queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("shows a failed run's reason, keeps earlier runs and offers to process again (7.2)", async () => {
    fakeApi(
      sessionRoutes({
        "GET /recordings/rec_1/pose-runs": {
          pose_runs: [
            run({ pose_run_id: "run_0" }),
            run({ pose_run_id: "run_1", state: "failed", pose_file_available: false, failure_reason: "Part of the video could not be decoded, so processing stopped. The original is kept." }),
          ],
        },
      }),
    );
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(await within(card).findByRole("alert")).toHaveTextContent("Part of the video could not be decoded");
    expect(within(card).getByRole("button", { name: "Process again" })).toBeEnabled();
    expect(within(card).getByText("Earlier runs, all kept (1)")).toBeInTheDocument();
    // The earlier complete run can still be opened.
    expect(within(card).getByRole("link", { name: "Open review" })).toHaveAttribute("href", "/recordings/rec_1/review?run=run_0");
  });

  it("says estimated 3D is unavailable, with the reason, when only that stage failed (7.3)", async () => {
    fakeApi(
      sessionRoutes({
        "GET /recordings/rec_1/pose-runs": {
          pose_runs: [run({ stages: { pose_2d: { state: "complete", reason: null }, pose_3d_estimated: { state: "failed", reason: "The model returned no estimated 3D landmarks for any frame with the person in it." } } })],
        },
      }),
    );
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(await within(card).findByTestId("no-3d")).toHaveTextContent("Estimated 3D unavailable for this recording.");
    expect(within(card).getByText(/returned no estimated 3D landmarks/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Open review" })).toBeInTheDocument();
  });

  it("offers no processing for a stored-only recording", async () => {
    const { calls } = fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [recording({ level_reached: "stored_only", review_possible: "no", level_reason: "No person was found." })], note: NOTE },
    });
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(within(card).queryByRole("button", { name: /Process/ })).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.includes("pose-runs"))).toBe(false);
  });
});

function reviewRoutes(file: unknown, runs: unknown[] = [run()], extra: Record<string, unknown> = {}) {
  return {
    "GET /recordings/rec_1": recording(),
    "GET /recordings/rec_1/pose-runs": { pose_runs: runs },
    "GET /pose-runs/run_1/pose": file,
    "GET /pose-runs/run_1/corrections": { corrections: [] },
    "GET /recordings/rec_1/observations": { observations: [] },
    ...extra,
  };
}

describe("Review workspace (stages 8 and 9)", () => {
  it("shows the example banner for example data, and the original video in every view (9.1, 9.2)", async () => {
    fakeApi(reviewRoutes(EXAMPLE));
    renderAt("/recordings/rec_1/review?run=run_1");
    expect(await screen.findByTestId("example-banner")).toHaveTextContent("Example data, not a result");
    for (const name of ["Video only", "Video with 2D skeleton", "Estimated 3D skeleton"]) {
      await userEvent.click(screen.getByRole("radio", { name }));
      expect(screen.getByTestId("original-video")).toHaveAttribute("src", "/api/recordings/rec_1/original");
    }
    expect(screen.getByTestId("label-3d")).toHaveTextContent("Estimated 3D, not a measurement");
    await userEvent.click(screen.getByRole("radio", { name: "Video only" }));
    expect(screen.queryByTestId("overlay-2d")).not.toBeInTheDocument();
  });

  it("never shows the example banner when real data is loaded (spec section 7)", async () => {
    const real = { ...EXAMPLE, is_example: false, example_notice: undefined };
    fakeApi(reviewRoutes(real));
    renderAt("/recordings/rec_1/review?run=run_1");
    expect(await screen.findByTestId("overlay-2d")).toBeInTheDocument();
    expect(screen.queryByTestId("example-banner")).not.toBeInTheDocument();
    expect(screen.queryByText(/Example data/)).not.toBeInTheDocument();
  });

  it("shows region status in text, draws inferred points differently and never draws unavailable ones (8.3, 8.4)", async () => {
    fakeApi(reviewRoutes(EXAMPLE));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 1 (frames 0 to 3), presentation time 0.033 s");
    // The frame controls seek the original video to that frame's presentation timestamp (8.2).
    expect((screen.getByTestId("original-video") as HTMLVideoElement).currentTime).toBeCloseTo(0.033367, 5);

    expect(screen.getByTestId("region-left_arm")).toHaveTextContent("inferred");
    expect(screen.getByTestId("region-left_leg")).toHaveTextContent("unavailable");
    expect(screen.getByTestId("region-head")).toHaveTextContent("seen");

    const overlay = screen.getByTestId("overlay-2d");
    const drawn = Array.from(overlay.querySelectorAll("circle")).map((c) => Number(c.getAttribute("data-index")));
    for (const i of [25, 27, 29, 31]) expect(drawn).not.toContain(i);
    expect(drawn).toHaveLength(33 - 4);
    for (const i of [13, 15, 17, 19, 21]) {
      const c = overlay.querySelector(`circle[data-index="${i}"]`)!;
      expect(c).toHaveAttribute("data-status", "inferred");
      expect(c).toHaveClass("point-inferred");
    }
    expect(overlay.querySelector('circle[data-index="0"]')).toHaveClass("point-seen");
    // Lines to an unavailable point are not drawn either; lines touching an inferred point are dashed.
    expect(overlay.querySelectorAll("line.bone-inferred").length).toBeGreaterThan(0);
    for (const l of Array.from(overlay.querySelectorAll("line"))) {
      expect(l.getAttribute("x1")).not.toBeNull();
    }
  });

  it("draws nothing on a frame without the athlete and says why (8.4)", async () => {
    fakeApi(reviewRoutes(EXAMPLE));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    const frameInput = screen.getByRole("spinbutton", { name: "Frame number" });
    await userEvent.clear(frameInput);
    await userEvent.type(frameInput, "2");
    expect(screen.getByTestId("subject-on-frame")).toHaveTextContent("No");
    expect(screen.getByTestId("overlay-2d").querySelectorAll("circle, line")).toHaveLength(0);
    for (const r of ["head", "trunk", "left_arm", "right_arm", "left_leg", "right_leg"]) {
      expect(screen.getByTestId(`region-${r}`)).toHaveTextContent("unavailable");
    }
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    expect(screen.getByTestId("subject-on-frame")).toHaveTextContent("Not checked (frame not decoded)");
    expect(screen.getByText("Frame could not be decoded (example).")).toBeInTheDocument();
  });

  it("shows only the estimated 3D points the model produced, inferred ones styled as inferred (9.3)", async () => {
    fakeApi(reviewRoutes(EXAMPLE));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    await userEvent.click(screen.getByRole("button", { name: "Next frame" }));
    await userEvent.click(screen.getByRole("radio", { name: "Estimated 3D skeleton" }));
    const view = screen.getByTestId("view-3d");
    const drawn = Array.from(view.querySelectorAll("circle"));
    expect(drawn).toHaveLength(33 - 4);
    expect(view.querySelector('circle[data-index="13"]')).toHaveClass("point-inferred");
    expect(view.querySelector('circle[data-index="25"]')).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "Side (z, y)" }));
    expect(screen.getByTestId("view-3d").querySelectorAll("circle")).toHaveLength(33 - 4);
    expect(screen.getByTestId("label-3d")).toHaveTextContent("Estimated 3D, not a measurement");
  });

  it("keeps video and 2D when estimated 3D failed, and says so in the 3D view (7.3)", async () => {
    const reason = "The model returned no estimated 3D landmarks for any frame with the person in it.";
    const file = {
      ...EXAMPLE,
      is_example: false,
      stages: { pose_2d: { state: "complete", reason: null }, pose_3d_estimated: { state: "failed", reason } },
      frames: EXAMPLE.frames.map((f: Record<string, unknown>) => ({ ...f, landmarks_3d_estimated: null })),
    };
    fakeApi(reviewRoutes(file));
    renderAt("/recordings/rec_1/review?run=run_1");
    expect(await screen.findByTestId("overlay-2d")).toBeInTheDocument();
    // Said on the page from the start, before the 3D view is picked.
    expect(screen.getByTestId("no-3d")).toHaveTextContent("Estimated 3D unavailable for this recording.");
    await userEvent.click(screen.getByRole("radio", { name: "Estimated 3D skeleton" }));
    expect(screen.getByTestId("no-3d-panel")).toHaveTextContent("Estimated 3D unavailable for this recording.");
    expect(screen.getAllByText(new RegExp(reason.slice(0, 30)))).toHaveLength(2);
    expect(screen.getByTestId("original-video")).toBeInTheDocument();
    expect(screen.queryByTestId("view-3d")).not.toBeInTheDocument();
  });

  it("lists runs without a pose file and their reasons, and shows the video when none finished (7.2)", async () => {
    fakeApi({
      "GET /recordings/rec_1/observations": { observations: [] },
      "GET /recordings/rec_1": recording(),
      "GET /recordings/rec_1/pose-runs": {
        pose_runs: [run({ state: "failed", pose_file_available: false, failure_reason: "Processing stopped because of an unexpected problem. The original is kept; try again." })],
      },
    });
    renderAt("/recordings/rec_1/review");
    expect(await screen.findByTestId("other-runs")).toHaveTextContent("Processing stopped because of an unexpected problem");
    expect(screen.getByText(/no finished processing run yet/)).toBeInTheDocument();
    expect(screen.getByTestId("original-video")).toBeInTheDocument();
  });

  it("says the athlete is followed by position and lists frames without the athlete (PR 10 review)", async () => {
    const file = {
      ...EXAMPLE,
      subject: { selection: "coach_selected", frame_index: 0, person_index: 1, confirmed_by: "coach", confirmed_at: "" },
      frames: EXAMPLE.frames.map((f: Record<string, unknown>, i: number) => (i === 0 ? { ...f, people_detected: 2 } : f)),
    };
    fakeApi(reviewRoutes(file));
    renderAt("/recordings/rec_1/review?run=run_1");
    expect(await screen.findByTestId("followed-by-position")).toHaveTextContent("followed from frame to frame by position, not by identity");
    expect(screen.getByTestId("not-found-count")).toHaveTextContent("Athlete not found or not checked on 2 of 4 frames.");
    expect(screen.getByTestId("several-on-frame")).toHaveTextContent("2 people found on this frame.");
    const list = screen.getByTestId("not-found-frames");
    expect(within(list).getByText("(not decoded)", { exact: false })).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("button", { name: "Frame 2" }));
    expect(screen.getByTestId("frame-info")).toHaveTextContent("Frame 2 (frames 0 to 3)");
    expect(screen.getByTestId("not-found-on-frame")).toHaveTextContent("Athlete not found on this frame.");
    expect(screen.getByTestId("overlay-2d").querySelectorAll("circle")).toHaveLength(0);
  });

  it("does not show the position note for a single person with no frame of several people", async () => {
    fakeApi(reviewRoutes(EXAMPLE));
    renderAt("/recordings/rec_1/review?run=run_1");
    await screen.findByTestId("overlay-2d");
    expect(screen.queryByTestId("followed-by-position")).not.toBeInTheDocument();
    expect(screen.queryByTestId("not-found-on-frame")).not.toBeInTheDocument();
  });
});
