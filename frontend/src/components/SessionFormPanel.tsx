import { useState } from "react";
import { api, type SessionOptions, type SessionRecord } from "../api";
import { messageOf, useLoad } from "../useLoad";
import { Problem } from "./Notice";

const DATE_SOURCE_LABEL: Record<SessionRecord["date_source"], string> = {
  entered: "I know the date",
  file_metadata: "Taken from the video file",
  unknown: "Unknown",
};

const AIM_LABEL: Record<SessionRecord["stated_aim"], string> = {
  basic: "Basic",
  enhanced: "Enhanced",
  research: "Research",
};

export function SessionFormPanel({ participantId, onCreated }: { participantId: string; onCreated: (s: SessionRecord) => void }) {
  const opts = useLoad<SessionOptions>(() => api.sessionOptions(), []);
  const [dateSource, setDateSource] = useState<SessionRecord["date_source"]>("unknown");
  const [date, setDate] = useState("");
  const [notes, setNotes] = useState("");
  const [aim, setAim] = useState<SessionRecord["stated_aim"]>("basic");
  const [problem, setProblem] = useState<string | null>(null);

  if (!opts.data) return opts.problem ? <Problem>{opts.problem}</Problem> : null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setProblem(null);
    try {
      const s = await api.createSession({
        participant_id: participantId,
        // Check 2.2: an unknown date is sent as no date, never as today.
        session_date: dateSource === "unknown" ? null : date || null,
        date_source: dateSource,
        notes,
        stated_aim: aim,
      });
      onCreated(s);
    } catch (err) {
      setProblem(messageOf(err));
    }
  }

  return (
    <form onSubmit={save} className="session-form" aria-label="New session">
      <fieldset>
        <legend>How will you add footage?</legend>
        {opts.data.entry_routes.map((r) => (
          <label key={r.key} className="choice">
            <input type="radio" name="entry" value={r.key} disabled={!r.available} defaultChecked={r.key === "existing_footage"} />
            {r.key === "existing_footage" ? "Analyse existing footage" : "Guided capture"}
            {!r.available && <span className="muted"> ({r.message})</span>}
          </label>
        ))}
      </fieldset>

      <fieldset>
        <legend>Session date</legend>
        {opts.data.date_sources.map((ds) => (
          <label key={ds} className="choice">
            <input type="radio" name="date-source" value={ds} checked={dateSource === ds} onChange={() => setDateSource(ds)} />
            {DATE_SOURCE_LABEL[ds]}
          </label>
        ))}
        {dateSource !== "unknown" && (
          <>
            <label htmlFor="session-date">Date</label>
            <input id="session-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </>
        )}
      </fieldset>

      <label htmlFor="aim">Aim</label>
      <select id="aim" value={aim} onChange={(e) => setAim(e.target.value as SessionRecord["stated_aim"])}>
        {opts.data.aims.map((a) => (
          <option key={a} value={a}>
            {AIM_LABEL[a]}
          </option>
        ))}
      </select>
      <p className="hint" data-testid="aim-help">
        {opts.data.aim_help}
      </p>

      <label htmlFor="notes">Notes (optional)</label>
      <textarea id="notes" value={notes} maxLength={10000} onChange={(e) => setNotes(e.target.value)} />

      <button type="submit">Create session</button>
      <Problem>{problem}</Problem>
    </form>
  );
}
