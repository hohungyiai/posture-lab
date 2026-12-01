import { useEffect, useState } from "react";
import { api, type CopiesToDelete as Data } from "../api";
import { messageOf } from "../useLoad";
import { Problem } from "./Notice";

/**
 * After a withdrawal, exports that were downloaded earlier must be deleted
 * (owner decision 2026-12-01). The app cannot delete a file on a device, so it
 * lists each one and records the coach's confirmation, and says it cannot check.
 */
export function CopiesToDelete() {
  const [data, setData] = useState<Data | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    try {
      setData(await api.copiesToDelete());
    } catch (e) {
      setProblem(messageOf(e));
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function confirm(id: string) {
    setBusy(id);
    setProblem(null);
    try {
      await api.confirmCopiesDeleted(id);
      await load();
    } catch (e) {
      setProblem(messageOf(e));
    } finally {
      setBusy(null);
    }
  }

  if (problem) return <Problem>{problem}</Problem>;
  if (!data || data.withdrawals.length === 0) return null;
  return (
    <section aria-labelledby="copies-h" className="flag-group" data-testid="copies-to-delete">
      <h2 id="copies-h">Downloaded copies to delete</h2>
      <p>{data.message}</p>
      {data.withdrawals.map((w) => (
        <div key={w.withdrawal_id}>
          <h3>Withdrawal on {w.withdrawn_at ? w.withdrawn_at.slice(0, 16).replace("T", " ") : "an unknown date"}</h3>
          <ul>
            {w.copies.map((c) => (
              <li key={c.filename + c.exported_at}>
                <code>{c.filename}</code>, downloaded by {c.exported_by} on {c.exported_at.slice(0, 16).replace("T", " ")}
                {c.include_originals ? ", with original videos" : ""}
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => confirm(w.withdrawal_id)} disabled={busy === w.withdrawal_id}>
            I have deleted these copies
          </button>
        </div>
      ))}
      <p className="hint">{data.confirm_note}</p>
    </section>
  );
}
