import { useEffect, useState } from "react";
import { api, exporting, type ExportEntry, type Participant } from "../api";
import { messageOf } from "../useLoad";
import { Info, Problem } from "./Notice";

/**
 * Export (stage 12). Blocked, with the missing scope named, unless consent
 * covers "export" (12.2). Original videos are a separate choice, off by
 * default, because they may show other people (12.5).
 */
export function ExportPanel({ sessionId, participantId }: { sessionId: string; participantId: string }) {
  const [participant, setParticipant] = useState<Participant | null>(null);
  const [history, setHistory] = useState<ExportEntry[] | null>(null);
  const [withOriginals, setWithOriginals] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api.participant(participantId).then((p) => live && setParticipant(p)).catch((e) => live && setProblem(messageOf(e)));
    exporting.list(sessionId).then((x) => live && setHistory(x.exports)).catch(() => live && setHistory(null));
    return () => {
      live = false;
    };
  }, [sessionId, participantId]);

  const permission = participant?.permissions.export;

  async function run() {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      const { blob, filename } = await exporting.run(sessionId, withOriginals);
      const url = URL.createObjectURL?.(blob);
      if (url) {
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
      }
      setDone(filename);
      exporting.list(sessionId).then((x) => setHistory(x.exports)).catch(() => undefined);
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="export-h" className="export">
      <h2 id="export-h">Export the session record</h2>
      <p>
        A zip with the session record (JSON) and the pose files. The record states it is a Basic descriptive record,{" "}
        {"not a validated measurement"}, and that consent was asserted by the coach and not confirmed by the athlete.
      </p>
      {permission && !permission.allowed && (
        <p className="notice notice-blocked" data-testid="export-blocked">
          {permission.message}
        </p>
      )}
      <label className="choice">
        <input type="checkbox" checked={withOriginals} onChange={(e) => setWithOriginals(e.target.checked)} />
        Also include the original videos
      </label>
      <p className="hint">If the athlete withdraws, you will be asked to delete every downloaded copy of this export.</p>
      <p className="hint">Off by default: original videos may show other people. Including them also needs the "export" scope.</p>
      <button type="button" onClick={run} disabled={busy || !permission?.allowed}>
        {busy ? "Preparing…" : "Export session record"}
      </button>
      <Problem>{problem}</Problem>
      {done && <Info>Saved as {done}.</Info>}
      {history && history.length > 0 && (
        <details>
          <summary>Earlier exports ({history.length})</summary>
          <ul data-testid="export-history">
            {history.map((x) => (
              <li key={x.export_id}>
                <code>{x.filename}</code>, {x.created_at.slice(0, 16).replace("T", " ")} by {x.created_by}, {x.include_originals ? "with original videos" : "without original videos"}.
                Record SHA-256 <code>{x.record_sha256.slice(0, 12)}…</code>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
