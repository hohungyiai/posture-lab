import { useState } from "react";
import { api, type ConsentForm, type Participant, type Scope } from "../api";
import { messageOf, useLoad } from "../useLoad";
import { Problem } from "./Notice";

type Adult = "yes" | "no" | "unsure";

export function ConsentFormPanel({
  participant,
  onSaved,
  onRefused,
}: {
  participant: Participant;
  onSaved: (result: { notice: string; code: string; participant: Participant }) => void;
  onRefused: () => void;
}) {
  const form = useLoad<ConsentForm>(() => api.consentForm(), []);
  const prev = participant.consent?.scopes;
  const [adult, setAdult] = useState<Adult | null>(null);
  const [scopes, setScopes] = useState<Record<Scope, boolean>>(
    prev ?? { record: false, process: false, retain: false, export: false },
  );
  const [basisNote, setBasisNote] = useState(participant.consent?.basis_note ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!form.data) return form.problem ? <Problem>{form.problem}</Problem> : null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (adult === null) {
      setProblem("Answer whether the athlete is 18 or over.");
      return;
    }
    setSaving(true);
    setProblem(null);
    try {
      const r = await api.assertConsent(participant.id, { adult_attested: adult, basis_note: basisNote, ...scopes });
      onSaved({ notice: r.notice, code: r.withdrawal_code, participant: r.participant });
    } catch (err) {
      setProblem(messageOf(err));
      onRefused();
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="consent-form" aria-label="Assert consent on the athlete's behalf">
      <p>
        You are recording consent on the athlete's behalf. It is stored as asserted by you and not yet confirmed by
        the athlete. The athlete gets a notice with a code they can use to withdraw.
      </p>

      <fieldset>
        <legend>{form.data.adult_question}</legend>
        {(["yes", "no", "unsure"] as Adult[]).map((a) => (
          <label key={a} className="choice">
            <input type="radio" name="adult" value={a} checked={adult === a} onChange={() => setAdult(a)} />
            {a === "yes" ? "Yes" : a === "no" ? "No" : "Not sure"}
          </label>
        ))}
        <p className="hint">Coach-asserted consent can only be saved for athletes who are 18 or over.</p>
      </fieldset>

      <fieldset>
        <legend>What you are asserting the athlete agreed to (tick each one separately)</legend>
        {form.data.scopes.map(({ key, label }) => (
          <label key={key} className="choice">
            <input
              type="checkbox"
              name={`scope-${key}`}
              checked={scopes[key]}
              onChange={(e) => setScopes({ ...scopes, [key]: e.target.checked })}
            />
            {label}
          </label>
        ))}
      </fieldset>

      <label htmlFor="basis-note">How you know (for example "signed club form held offline")</label>
      <textarea id="basis-note" value={basisNote} maxLength={2000} onChange={(e) => setBasisNote(e.target.value)} />

      <button type="submit" disabled={saving}>
        Save consent and make the athlete's notice
      </button>
      <Problem>{problem}</Problem>
    </form>
  );
}

