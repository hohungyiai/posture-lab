import { useState } from "react";
import { api } from "../api";
import { messageOf } from "../useLoad";

// W.1: reachable without signing in, shows nothing about anyone, links nowhere else in the app.
export function WithdrawPage() {
  const [code, setCode] = useState("");
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.withdraw(code);
      setResult({ ok: true, message: r.message });
      setCode("");
    } catch (err) {
      setResult({ ok: false, message: messageOf(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="withdraw-page">
      <h1>Withdraw from Posture Lab</h1>
      <p>
        Enter the code from the notice your coach gave you. Withdrawing stops all processing and deletes your
        recordings, the data made from them and the notes about them. You do not need to ask your coach.
      </p>
      {result?.ok ? (
        <p role="status" className="notice notice-info">
          {result.message}
        </p>
      ) : (
        <form onSubmit={submit}>
          <label htmlFor="code">Withdrawal code</label>
          <input
            id="code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoComplete="off"
            placeholder="XXXX-XXXX-XXXX-XXXX"
          />
          <button type="submit" disabled={busy || code.trim().length < 4}>
            Withdraw
          </button>
          {result && !result.ok && (
            <p role="alert" className="notice notice-blocked">
              {result.message}
            </p>
          )}
        </form>
      )}
    </main>
  );
}
