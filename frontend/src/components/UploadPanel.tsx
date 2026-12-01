import { useRef, useState } from "react";
import { media, type UploadResult } from "../api";
import { messageOf } from "../useLoad";
import { Problem } from "./Notice";

const REVIEW_TEXT: Record<UploadResult["review_possible"], string> = {
  not_assessed: "Not checked yet. Run the people check below to find out.",
  yes: "Can be reviewed.",
  no: "Cannot be reviewed.",
};

// Checks 4.1, 4.4, 4.5 and 4.6: one or more files, each reported on its own;
// "Upload received" and "What can be reviewed" are two separate facts.
export function UploadPanel({ sessionId, onUploaded }: { sessionId: string; onUploaded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [results, setResults] = useState<{ recordings: UploadResult[]; note: string } | null>(null);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (files.length === 0) return;
    setBusy(true);
    setProblem(null);
    try {
      setResults(await media.upload(sessionId, files));
      setFiles([]);
      if (input.current) input.current.value = "";
      onUploaded();
    } catch (err) {
      setResults(null);
      setProblem(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="upload-h">
      <h2 id="upload-h">Add footage</h2>
      <form onSubmit={send}>
        <label htmlFor="files">Video files (you can choose several)</label>
        <input
          id="files"
          ref={input}
          type="file"
          accept="video/*"
          multiple
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
        {files.length > 1 && (
          <p className="hint">
            Each file is reviewed on its own. How the files relate to each other is recorded as unknown, and they are
            never played or combined together.
          </p>
        )}
        <button type="submit" disabled={busy || files.length === 0}>
          {busy ? "Uploading…" : "Upload"}
        </button>
      </form>
      <Problem>{problem}</Problem>

      {results && (
        <div aria-label="Upload results">
          <p className="muted">{results.note}</p>
          <table className="facts-table">
            <thead>
              <tr>
                <th>File</th>
                <th>Upload received</th>
                <th>What can be reviewed</th>
              </tr>
            </thead>
            <tbody>
              {results.recordings.map((r, i) => (
                <tr key={`${r.original_filename}-${i}`} data-testid="upload-row">
                  <td>{r.original_filename}</td>
                  <td>
                    {r.upload.state === "received" ? (
                      "Yes"
                    ) : (
                      <span>
                        No. {r.upload.reason}
                        {r.upload.retry_possible ? " Choose the file again to retry." : ""}
                      </span>
                    )}
                  </td>
                  <td>{r.upload.state === "received" ? REVIEW_TEXT[r.review_possible] : "Nothing, the upload did not complete."}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
