// Check 1.6: the printable notice. The code is shown only here, once.
export function NoticePanel({ notice, code, onDone }: { notice: string; code: string; onDone: () => void }) {
  return (
    <section className="notice-panel" aria-labelledby="notice-h">
      <h2 id="notice-h">Notice for the athlete</h2>
      <p className="notice notice-info">
        Print this or give it to the athlete now. The withdrawal code <strong className="code">{code}</strong> is
        shown only once. If it is lost, save consent again to make a new notice; earlier codes keep working.
      </p>
      <pre className="printable" data-testid="notice-text">
        {notice}
      </pre>
      <div className="no-print">
        <button type="button" onClick={() => window.print()}>
          Print notice
        </button>{" "}
        <button type="button" onClick={onDone}>
          I have given the notice to the athlete
        </button>
      </div>
    </section>
  );
}
