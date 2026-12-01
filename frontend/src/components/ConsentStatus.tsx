import type { Participant, Scope } from "../api";
import { SCOPES } from "../api";

const SCOPE_LABEL: Record<Scope, string> = {
  record: "Store recordings",
  process: "Run pose tracking",
  retain: "Keep data after the session",
  export: "Export the session record",
};

// Check 1.4: the status sentence always comes from the API, which only ever says
// "Asserted by coach, not yet confirmed by athlete" for active consent.
export function ConsentStatus({ participant }: { participant: Participant }) {
  return (
    <p className="consent-status" data-testid="consent-status">
      <span className="label">Consent: </span>
      {participant.consent_status}
    </p>
  );
}

export function ScopeList({ participant }: { participant: Participant }) {
  return (
    <ul className="scope-list" aria-label="What the asserted consent covers">
      {SCOPES.map((scope) => {
        const p = participant.permissions[scope];
        return (
          <li key={scope} data-testid={`scope-${scope}`}>
            <span className="scope-name">{SCOPE_LABEL[scope]}</span>
            {": "}
            {p.allowed ? <span>covered</span> : <span>{p.message}</span>}
          </li>
        );
      })}
    </ul>
  );
}
