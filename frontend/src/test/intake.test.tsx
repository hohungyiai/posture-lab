import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { fakeApi } from "./fakeApi";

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
  entry_route: "existing_footage", stated_aim: "enhanced", highest_level_possible: "basic",
  level_reason: "Enhanced needs documented relationships between recordings. In this prototype every relationship is marked unknown, so the most a recording can reach is Basic.",
  created_by: "coach", created_at: "",
};
const NOTE = "Each file is reviewed on its own. Relationships between files are unknown.";

function recording(overrides: Record<string, unknown> = {}) {
  return {
    recording_id: "rec_1", session_id: "s1", original_filename: "clip1.mp4", created_by: "coach", created_at: "",
    upload: { state: "received", reason: null }, review_possible: "not_assessed",
    original: { sha256: "a".repeat(64), size_bytes: 1234, read_only: true },
    metadata: { codec: "h264", width_px: 1920, height_px: 1080, nominal_frame_rate: 29.97, creation_time: "unknown", device_make: "unknown" },
    relationship: "unknown", relationship_statement: null,
    intake: { state: "not_assessed", people_detected: "not_assessed", subject: null },
    quality: null, level_reached: "not_assessed", level_reason: null,
    spatial_status: "not required for this output", timing_status: "provided but unverified", latest_pose_run_id: null,
    ...overrides,
  };
}

const CHECKED_SEVERAL = recording({
  intake: {
    state: "complete", people_detected: "several", subject_choice_needed: true,
    scope_note: "The pose model's documentation lists images with more than one person as outside its intended use.",
    failure_reason: null, subject: null, checked_at: "",
  },
  quality: {
    decodable: "yes", frames_decoded: 372, subject_detected: "yes", frames_checked: 30,
    frames_checked_with_a_person: 30, frames_checked_with_several_people: 3, body_regions: "not_assessed",
    body_regions_note: "Shown after pose processing.", resolution_as_read: { width_px: 1920, height_px: 1080 },
    nominal_frame_rate_as_read: 29.97, cut_offs: { sample_count: 30, engineering_default: true, validated_threshold: false },
  },
  level_reached: "not_assessed",
  level_reason: "More than one person was found. Choose the athlete to continue.",
});

describe("Import (stage 4)", () => {
  it("reports upload received and what can be reviewed as separate facts, per file (4.1, 4.4, 4.5, 4.6)", async () => {
    const { calls } = fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [], note: NOTE },
      "POST /sessions/s1/recordings": {
        json: {
          recordings: [
            { recording_id: "rec_1", original_filename: "clip1.mp4", upload: { state: "received", reason: null }, review_possible: "not_assessed", relationship: "unknown" },
            { recording_id: null, original_filename: "broken.mov", upload: { state: "failed", code: "unreadable", reason: "The file could not be read as video.", retry_possible: true }, review_possible: "no", relationship: "unknown" },
          ],
          note: NOTE,
        },
      },
    });
    renderAt("/sessions/s1");
    const input = await screen.findByLabelText(/Video files/);
    await userEvent.upload(input, [new File(["a"], "clip1.mp4", { type: "video/mp4" }), new File(["b"], "broken.mov", { type: "video/quicktime" })]);
    expect(screen.getByText(/Each file is reviewed on its own/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));

    const rows = await screen.findAllByTestId("upload-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getAllByRole("cell")[1]).toHaveTextContent("Yes");
    expect(within(rows[0]).getAllByRole("cell")[2]).toHaveTextContent("Not checked yet");
    expect(within(rows[1]).getAllByRole("cell")[1]).toHaveTextContent("The file could not be read as video. Choose the file again to retry.");
    expect(within(rows[1]).getAllByRole("cell")[2]).toHaveTextContent("Nothing, the upload did not complete.");
    expect(calls.some((c) => c.method === "POST" && c.path === "/sessions/s1/recordings")).toBe(true);
  });

  it("shows the consent block when storing is not covered", async () => {
    fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": {
        status: 403,
        json: { detail: { code: "consent_scope_missing", missing_scope: "record", reason: "scope_not_ticked", message: 'Blocked: the consent asserted for this athlete does not include "record" (store recordings).' } },
      },
    });
    renderAt("/sessions/s1");
    expect(await screen.findByRole("alert")).toHaveTextContent('does not include "record"');
  });

  it("shows the session's aim reason (6.5)", async () => {
    fakeApi({ "GET /sessions/s1": SESSION, "GET /sessions/s1/recordings": { recordings: [], note: NOTE } });
    renderAt("/sessions/s1");
    expect(await screen.findByText(/the most a recording can reach is Basic/)).toBeInTheDocument();
  });
});

describe("Recording facts and evidence check (4.3, 6.1 to 6.4)", () => {
  it("shows unknown metadata as unknown and spatial and timing status separately", async () => {
    fakeApi({ "GET /sessions/s1": SESSION, "GET /sessions/s1/recordings": { recordings: [recording()], note: NOTE } });
    renderAt("/sessions/s1");
    const card = await screen.findByTestId("recording-card");
    expect(within(card).getByText("Creation time in file").closest("tr")).toHaveTextContent("unknown");
    expect(within(card).getByText(/Not known for this file: Creation time in file, Device make/)).toBeInTheDocument();
    expect(within(card).getByTestId("spatial-status")).toHaveTextContent("not required for this output");
    expect(within(card).getByTestId("timing-status")).toHaveTextContent("provided but unverified");
    expect(within(card).getByTestId("level")).toHaveTextContent("Not checked yet");
  });

  it("reports quality as counts with the engineering-default label, and no badge or percentage", async () => {
    fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [recording()], note: NOTE },
      "POST /recordings/rec_1/intake": CHECKED_SEVERAL,
      "GET /recordings/rec_1/people?frame_index=0": {
        frame_index: 0, people: [], scope_note: null, note: "These boxes are not stored. Only the person you choose is kept.",
      },
    });
    renderAt("/sessions/s1");
    await userEvent.click(await screen.findByRole("button", { name: "Check for people" }));
    const card = screen.getByTestId("recording-card");
    expect(await within(card).findByTestId("frames-with-person")).toHaveTextContent("30 of 30 frames checked");
    expect(within(card).getByText("3 of 30 frames checked")).toBeInTheDocument();
    expect(within(card).getByTestId("cutoff-label")).toHaveTextContent("engineering default");
    expect(within(card).getByTestId("cutoff-label")).toHaveTextContent("not a validated threshold");
    expect(within(card).getByTestId("settings")).toHaveTextContent("sample count30");
    expect(card.textContent).not.toMatch(/\d\s?%/);
    expect(card.textContent).not.toMatch(/\b(pass|fail(ed)?|score|grade)\b/i);
  });

  it("shows a failed check with its reason and keeps the original", async () => {
    fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": {
        recordings: [recording({ intake: { state: "failed", people_detected: "not_assessed", failure_reason: "The video could not be decoded for checking.", subject: null }, level_reached: "stored_only", level_reason: "The video could not be decoded for checking.", review_possible: "no" })],
        note: NOTE,
      },
    });
    renderAt("/sessions/s1");
    expect(await screen.findByText(/The check could not run/)).toHaveTextContent("The original is kept.");
    expect(screen.getByTestId("level")).toHaveTextContent("Stored only");
    expect(screen.getByTestId("review-possible")).toHaveTextContent("Cannot be reviewed");
  });
});

describe("Subject choice (5.2, 5.4)", () => {
  it("shows the scope note and stores the coach's pick for the frame shown", async () => {
    const chosen = recording({
      ...CHECKED_SEVERAL,
      intake: { ...CHECKED_SEVERAL.intake, subject_choice_needed: false, subject: { selection: "coach_selected", frame_index: 10, person_index: 1, confirmed_by: "coach", confirmed_at: "2026-12-01T10:00:00Z" } },
      level_reached: "basic", level_reason: null, review_possible: "yes",
    });
    const { calls } = fakeApi({
      "GET /sessions/s1": SESSION,
      "GET /sessions/s1/recordings": { recordings: [CHECKED_SEVERAL], note: NOTE },
      "GET /recordings/rec_1/people?frame_index=0": { frame_index: 0, people: [], scope_note: null },
      "GET /recordings/rec_1/people?frame_index=10": {
        frame_index: 10,
        people: [
          { person_index: 0, box_px: { x0: 10, y0: 10, x1: 100, y1: 300 } },
          { person_index: 1, box_px: { x0: 200, y0: 20, x1: 300, y1: 310 } },
        ],
        scope_note: "The pose model's documentation lists images with more than one person as outside its intended use.",
        note: "These boxes are not stored. Only the person you choose is kept.",
      },
      "POST /recordings/rec_1/subject": chosen,
    });
    renderAt("/sessions/s1");
    expect(await screen.findByText(/outside its intended use/)).toBeInTheDocument();
    expect(await screen.findByText(/No one was found on this frame/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Forward 10 frames" }));
    await userEvent.click(await screen.findByRole("button", { name: "Person 2 is the athlete" }));
    expect(calls.find((c) => c.method === "POST" && c.path === "/recordings/rec_1/subject")?.body).toEqual({ frame_index: 10, person_index: 1 });
    expect(await screen.findByText(/Athlete chosen by coach on frame 10/)).toBeInTheDocument();
    // The model-scope note stays on the card after the pick (licence record in #2).
    expect(screen.getByTestId("scope-note")).toHaveTextContent("outside its intended use");
    expect(screen.queryByRole("button", { name: /is the athlete/ })).not.toBeInTheDocument();
    expect(screen.getByTestId("level")).toHaveTextContent("Basic");
  });
});

it("opens the picker on the first frame with several people when that is reported", async () => {
  fakeApi({
    "GET /sessions/s1": SESSION,
    "GET /sessions/s1/recordings": {
      recordings: [{ ...CHECKED_SEVERAL, intake: { ...CHECKED_SEVERAL.intake, frames_with_several_people_indices: [24, 48] } }],
      note: NOTE,
    },
    "GET /recordings/rec_1/people?frame_index=24": {
      frame_index: 24, people: [{ person_index: 0, box_px: { x0: 1, y0: 1, x1: 9, y1: 9 } }], scope_note: null,
    },
  });
  renderAt("/sessions/s1");
  expect(await screen.findByRole("button", { name: "Person 1 is the athlete" })).toBeInTheDocument();
  expect(screen.getByLabelText("Frame")).toHaveValue(24);
});
