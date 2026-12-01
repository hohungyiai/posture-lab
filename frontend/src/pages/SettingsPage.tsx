import { useEffect, useState } from "react";
import { api } from "../api";
import { Problem } from "../components/Notice";
import { messageOf, useLoad } from "../useLoad";

export function SettingsPage() {
  const { data, problem, reload } = useLoad(() => api.settings(), []);
  const [days, setDays] = useState("");
  const [url, setUrl] = useState("");
  const [saveProblem, setSaveProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    if (data) {
      setDays(data.retention_days ?? "");
      setUrl(data.withdrawal_page_url ?? "");
    }
  }, [data]);

  async function save(key: string, value: string) {
    setSaveProblem(null);
    setSaved(null);
    try {
      await api.putSetting(key, value.trim() || null);
      setSaved("Saved.");
      await reload();
    } catch (err) {
      setSaveProblem(messageOf(err));
    }
  }

  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return <p>Loading…</p>;

  return (
    <div>
      <h1>Settings</h1>

      <section aria-labelledby="ret-h">
        <h2 id="ret-h">Retention period</h2>
        <p>
          How many days to keep records. There is no built-in default: until you set one, nothing is flagged as past
          retention. The right period still needs the PDPA review.
        </p>
        <label htmlFor="retention-days">Days</label>
        <input id="retention-days" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} />
        <button type="button" onClick={() => save("retention_days", days)}>
          Save retention period
        </button>
        <p className="muted">Currently: {data.retention_days ? `${data.retention_days} days` : "not set"}</p>
      </section>

      <section aria-labelledby="wd-h">
        <h2 id="wd-h">Withdrawal page address</h2>
        <p>
          The address printed on each athlete's notice. Athletes use it to withdraw without asking you, so it has to be
          one they can open. While Posture Lab runs only on this computer, athletes cannot reach it from their own
          devices.
        </p>
        <label htmlFor="withdrawal-url">Address</label>
        <input id="withdrawal-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="http://…/withdraw" />
        <button type="button" onClick={() => save("withdrawal_page_url", url)}>
          Save address
        </button>
        <p className="muted">Currently: {data.withdrawal_page_url ?? "not set"}</p>
      </section>

      {saved && <p role="status">{saved}</p>}
      <Problem>{saveProblem}</Problem>
    </div>
  );
}
