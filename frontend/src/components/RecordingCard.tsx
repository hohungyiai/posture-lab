import { useState } from "react";
import { media, type RecordingView } from "../api";
import { messageOf } from "../useLoad";
import { Info, Problem } from "./Notice";
import { ProcessingPanel } from "./ProcessingPanel";
import { SubjectPicker } from "./SubjectPicker";

const LEVEL_LABEL: Record<RecordingView["level_reached"], string> = {
  not_assessed: "Not checked yet",
  basic: "Basic",
  stored_only: "Stored only",
};

const METADATA_LABEL: Record<string, string> = {
  container: "Container",
  codec: "Codec",
  width_px: "Width (pixels)",
  height_px: "Height (pixels)",
  nominal_frame_rate: "Nominal frame rate",
  duration_seconds: "Duration (seconds)",
  frame_count_reported: "Frame count in file",
  timestamp_source: "Timestamp source",
  creation_time: "Creation time in file",
  device_make: "Device make",
  device_model: "Device model",
  lens: "Lens",
};

function show(value: unknown): string {
  if (value === null || value === undefined) return "unknown";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function isMissing(value: unknown) {
  return value === null || value === undefined || value === "unknown";
}

// "N of M frames checked": shares are counts, never percentages (copy rule, contract 3.4).
function ofChecked(n: unknown, total: unknown) {
  if (isMissing(n) || isMissing(total)) return "unknown";
  return `${n} of ${total} frames checked`;
}

export function RecordingCard({ recording, onChange }: { recording: RecordingView; onChange: (r: RecordingView) => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const r = recording;
  const q = r.quality;
  const metaEntries = Object.entries(r.metadata ?? {});
  const missing = metaEntries.filter(([, v]) => isMissing(v)).map(([k]) => METADATA_LABEL[k] ?? k);

  async function check() {
    setBusy(true);
    setProblem(null);
    try {
      onChange(await media.intake(r.recording_id));
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="recording-card" aria-label={`Recording ${r.original_filename}`} data-testid="recording-card">
      <h3>{r.original_filename}</h3>

      <dl className="facts">
        <dt>Upload received</dt>
        <dd>Yes, stored unchanged and read-only.</dd>
        <dt>What can be reviewed</dt>
        <dd data-testid="review-possible">
          {r.review_possible === "yes" ? "Can be reviewed" : r.review_possible === "no" ? "Cannot be reviewed" : "Not checked yet"}
        </dd>
        <dt>Level reached</dt>
        <dd data-testid="level">
          {LEVEL_LABEL[r.level_reached]}
          {r.level_reason ? `. ${r.level_reason}` : ""}
        </dd>
        <dt>Where (spatial reference)</dt>
        <dd data-testid="spatial-status">{r.spatial_status}</dd>
        <dt>When (timing reference)</dt>
        <dd data-testid="timing-status">{r.timing_status}</dd>
        <dt>Relationship to other files</dt>
        <dd>Unknown. Reviewed on its own.</dd>
        <dt>SHA-256 of the original</dt>
        <dd>
          <code title={r.original.sha256}>{r.original.sha256.slice(0, 16)}…</code> ({r.original.size_bytes} bytes)
        </dd>
      </dl>

      <details>
        <summary>File details as read ({missing.length} missing)</summary>
        <table className="facts-table">
          <tbody>
            {metaEntries.map(([k, v]) => (
              <tr key={k}>
                <th scope="row">{METADATA_LABEL[k] ?? k}</th>
                <td>{show(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>

      <section aria-label="Evidence check">
        <h4>Evidence check</h4>
        {r.intake.state === "not_assessed" && <p>No check has run yet. It looks for people on frames spread across the recording.</p>}
        {r.intake.state === "failed" && (
          <Problem>
            The check could not run. {r.intake.failure_reason} The original is kept.
          </Problem>
        )}
        {q && (
          <table className="facts-table" aria-label="Quality facts">
            <tbody>
              <tr>
                <th scope="row">Decodable</th>
                <td>{q.decodable === "yes" ? "Yes" : "No"}</td>
              </tr>
              <tr>
                <th scope="row">Frames decoded</th>
                <td>{show(q.frames_decoded)}</td>
              </tr>
              <tr>
                <th scope="row">A person found on</th>
                <td data-testid="frames-with-person">{ofChecked(q.frames_checked_with_a_person, q.frames_checked)}</td>
              </tr>
              <tr>
                <th scope="row">Several people found on</th>
                <td>{ofChecked(q.frames_checked_with_several_people, q.frames_checked)}</td>
              </tr>
              <tr>
                <th scope="row">Body regions</th>
                <td>{q.body_regions_note ?? show(q.body_regions)}</td>
              </tr>
              <tr>
                <th scope="row">Resolution as read</th>
                <td>
                  {show(q.resolution_as_read?.width_px)} × {show(q.resolution_as_read?.height_px)} pixels
                </td>
              </tr>
              <tr>
                <th scope="row">Nominal frame rate as read</th>
                <td>{show(q.nominal_frame_rate_as_read)}</td>
              </tr>
            </tbody>
          </table>
        )}
        {q?.cut_offs && (
          <details>
            <summary>Settings used for this check</summary>
            <p className="hint" data-testid="cutoff-label">
              Each setting here is an engineering default chosen to make the software work, not a validated threshold.
            </p>
            <dl className="facts settings" data-testid="settings">
              {Object.entries(q.cut_offs)
                .filter(([k]) => k !== "engineering_default" && k !== "validated_threshold")
                .map(([k, v]) => (
                  <div key={k}>
                    <dt>{k.replace(/_/g, " ")}</dt>
                    <dd>{show(v)}</dd>
                  </div>
                ))}
            </dl>
          </details>
        )}
        {missing.length > 0 && (
          <p className="muted">
            Not known for this file: {missing.join(", ")}.
          </p>
        )}
        <button type="button" onClick={check} disabled={busy}>
          {busy ? "Checking…" : r.intake.state === "not_assessed" ? "Check for people" : "Check again"}
        </button>
        <Problem>{problem}</Problem>
      </section>

      {/* Kept visible after a pick: the recording still has more than one person in it. */}
      {r.intake.scope_note && (
        <Info>
          <span data-testid="scope-note">{r.intake.scope_note}</span>
        </Info>
      )}

      {r.intake.subject_choice_needed ? (
        <SubjectPicker recording={r} onChosen={onChange} />
      ) : (
        r.intake.subject?.selection === "coach_selected" && (
          <Info>
            Athlete chosen by {r.intake.subject.confirmed_by} on frame {r.intake.subject.frame_index}
            {r.intake.subject.confirmed_at ? `, ${r.intake.subject.confirmed_at.slice(0, 16).replace("T", " ")}` : ""}.
          </Info>
        )
      )}

      <ProcessingPanel recording={r} />
    </article>
  );
}
