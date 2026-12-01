import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { CopiesToDelete } from "../components/CopiesToDelete";
import { Info, Problem } from "../components/Notice";
import { messageOf, useLoad } from "../useLoad";

export function HomePage() {
  const { data, problem, loading, reload } = useLoad(() => api.home(), []);
  const [pseudonym, setPseudonym] = useState("");
  const [createProblem, setCreateProblem] = useState<string | null>(null);
  const [retryNote, setRetryNote] = useState<string | null>(null);
  const navigate = useNavigate();

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setCreateProblem(null);
    try {
      const p = await api.createParticipant(pseudonym.trim() || null);
      navigate(`/athletes/${p.id}`);
    } catch (err) {
      setCreateProblem(messageOf(err));
    }
  }

  async function retry() {
    try {
      const r = await api.retryPendingDeletions();
      setRetryNote(`Deletions finished on this attempt: ${r.completed}.`);
      await reload();
    } catch (err) {
      setRetryNote(messageOf(err));
    }
  }

  if (loading && !data) return <p>Loading…</p>;
  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return null;

  const { retention, participants } = data;
  const pending = retention.flags.filter((f) => f.kind === "deletion_pending");
  const others = retention.flags.filter((f) => f.kind !== "deletion_pending");
  const pseudonymOf = (id: string) => participants.find((p) => p.id === id)?.pseudonym ?? id;

  return (
    <div>
      <h1>Home</h1>

      <CopiesToDelete />

      <section aria-labelledby="retention-h">
        <h2 id="retention-h">Retention</h2>
        {retention.retention_message ? (
          <Info>
            {retention.retention_message} <Link to="/settings">Open settings</Link>
          </Info>
        ) : (
          <p>Retention period: {retention.retention_days} days.</p>
        )}
        {pending.length > 0 && (
          <div className="flag-group">
            <h3>Withdrawals waiting for deletion</h3>
            <ul>
              {pending.map((f) => (
                <li key={f.participant_id}>{f.message}</li>
              ))}
            </ul>
            <button type="button" onClick={retry}>
              Try deleting again
            </button>
            {retryNote && <p>{retryNote}</p>}
          </div>
        )}
        {others.length > 0 && (
          <ul className="flag-list" aria-label="Records flagged for retention">
            {others.map((f, i) => (
              <li key={`${f.kind}-${f.session_id ?? f.participant_id}-${i}`}>
                <Link to={`/athletes/${f.participant_id}`}>{pseudonymOf(f.participant_id)}</Link>: {f.message}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="athletes-h">
        <h2 id="athletes-h">Athletes</h2>
        {participants.length === 0 ? (
          <p>No athlete profiles yet.</p>
        ) : (
          <ul className="athlete-list">
            {participants.map((p) => (
              <li key={p.id}>
                <Link to={`/athletes/${p.id}`}>{p.pseudonym}</Link>
                <span className="muted"> · {p.consent_status}</span>
              </li>
            ))}
          </ul>
        )}

        <form onSubmit={create} className="inline-form">
          <label htmlFor="pseudonym">Pseudonymous ID (leave empty to have one made for you)</label>
          <input
            id="pseudonym"
            value={pseudonym}
            maxLength={64}
            onChange={(e) => setPseudonym(e.target.value)}
            placeholder="for example ATH-01"
            autoComplete="off"
          />
          <p className="hint">Do not use the athlete's name. No name, date of birth or contact details are stored.</p>
          <button type="submit">Add athlete profile</button>
        </form>
        <Problem>{createProblem}</Problem>
      </section>
    </div>
  );
}
