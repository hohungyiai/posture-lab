import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, compare } from "../api";
import { ConsentFormPanel } from "../components/ConsentFormPanel";
import { ConsentStatus, ScopeList } from "../components/ConsentStatus";
import { NoticePanel } from "../components/NoticePanel";
import { Problem } from "../components/Notice";
import { SessionFormPanel } from "../components/SessionFormPanel";
import { AIM_LABEL } from "../labels";
import { useLoad } from "../useLoad";
import { whereText } from "../review/ObservationsPanel";

export function AthletePage() {
  const { participantId = "" } = useParams();
  const participant = useLoad(() => api.participant(participantId), [participantId]);
  const sessions = useLoad(() => api.sessions(participantId), [participantId]);
  const [editingConsent, setEditingConsent] = useState(false);
  const [notice, setNotice] = useState<{ notice: string; code: string } | null>(null);
  const [addingSession, setAddingSession] = useState(false);

  if (participant.problem) return <Problem>{participant.problem}</Problem>;
  const p = participant.data;
  if (!p) return <p>Loading…</p>;

  const blockedByAge = p.adult_attested === "no" || p.adult_attested === "unsure";

  return (
    <div>
      <p>
        <Link to="/">Home</Link>
      </p>
      <h1>Athlete {p.pseudonym}</h1>

      <section aria-labelledby="consent-h">
        <h2 id="consent-h">Consent</h2>
        <ConsentStatus participant={p} />
        {p.consent && (
          <p className="muted">
            Version {p.consent.version}, asserted by {p.consent.asserted_by} on {p.consent.asserted_at.slice(0, 10)}.
            Basis: {p.consent.basis_note || "none given"}.
          </p>
        )}
        <ScopeList participant={p} />

        {notice ? (
          <NoticePanel notice={notice.notice} code={notice.code} onDone={() => setNotice(null)} />
        ) : editingConsent ? (
          <ConsentFormPanel
            participant={p}
            onSaved={(r) => {
              setEditingConsent(false);
              setNotice({ notice: r.notice, code: r.code });
              participant.setData(r.participant);
            }}
            onRefused={() => void participant.reload()}
          />
        ) : (
          <button type="button" onClick={() => setEditingConsent(true)}>
            {p.consent || blockedByAge ? "Change consent" : "Assert consent"}
          </button>
        )}
      </section>

      <section aria-labelledby="sessions-h">
        <h2 id="sessions-h">Sessions</h2>
        {sessions.problem && <Problem>{sessions.problem}</Problem>}
        {sessions.data && sessions.data.length === 0 && <p>No sessions yet.</p>}
        {sessions.data && sessions.data.length > 0 && (
          <ul className="session-list">
            {sessions.data.map((s) => (
              <li key={s.id}>
                <Link to={`/sessions/${s.id}`}>
                  Session, date {s.session_date === "unknown" ? "unknown" : s.session_date}
                </Link>
                <span className="muted">
                  {" "}
                  · aim {AIM_LABEL[s.stated_aim]}
                  {s.level_reason ? `. ${s.level_reason}` : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
        {addingSession ? (
          <SessionFormPanel
            participantId={p.id}
            onCreated={() => {
              setAddingSession(false);
              void sessions.reload();
            }}
          />
        ) : (
          <button type="button" onClick={() => setAddingSession(true)}>
            New session
          </button>
        )}
      </section>

      <SavedComparisons participantId={p.id} />
    </div>
  );
}

function SavedComparisons({ participantId }: { participantId: string }) {
  const saved = useLoad(() => compare.forParticipant(participantId), [participantId]);
  return (
    <section aria-labelledby="comparisons-h">
      <h2 id="comparisons-h">Saved comparisons</h2>
      {saved.problem && <Problem>{saved.problem}</Problem>}
      {saved.data && saved.data.comparisons.length === 0 && <p>None saved.</p>}
      {saved.data && saved.data.comparisons.length > 0 && (
        <ul data-testid="saved-comparisons">
          {saved.data.comparisons.map((c) => (
            <li key={c.comparison_id}>
              <Link to={`/compare?id=${c.comparison_id}`}>
                {whereText(c.observation_a)} and {whereText(c.observation_b)}
              </Link>
              <span className="muted"> · comparability not established</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
