import { Link, useParams } from "react-router-dom";
import { api, media } from "../api";
import { Info, Problem } from "../components/Notice";
import { RecordingCard } from "../components/RecordingCard";
import { UploadPanel } from "../components/UploadPanel";
import { AIM_LABEL, DATE_SOURCE_LABEL } from "../labels";
import { useLoad } from "../useLoad";

export function SessionPage() {
  const { sessionId = "" } = useParams();
  const session = useLoad(() => api.session(sessionId), [sessionId]);
  const recordings = useLoad(() => media.list(sessionId), [sessionId]);

  if (session.problem) return <Problem>{session.problem}</Problem>;
  const data = session.data;
  if (!data) return <p>Loading…</p>;

  return (
    <div>
      <p>
        <Link to={`/athletes/${data.participant_id}`}>Back to athlete</Link>
      </p>
      <h1>Session, date {data.session_date}</h1>
      <p>
        <Link to={`/sessions/${sessionId}/overview`}>Session overview</Link>
      </p>
      <dl className="facts">
        <dt>Date source</dt>
        <dd>{DATE_SOURCE_LABEL[data.date_source]}</dd>
        <dt>Entry route</dt>
        <dd>Existing footage</dd>
        <dt>Aim</dt>
        <dd>{AIM_LABEL[data.stated_aim]}</dd>
        <dt>Notes</dt>
        <dd>{data.notes || "none"}</dd>
      </dl>
      {data.level_reason && <Info>{data.level_reason}</Info>}

      <UploadPanel sessionId={sessionId} onUploaded={() => void recordings.reload()} />

      <section aria-labelledby="recordings-h">
        <h2 id="recordings-h">Recordings</h2>
        {recordings.problem && <Problem>{recordings.problem}</Problem>}
        {recordings.data && (
          <>
            {recordings.data.recordings.length === 0 ? (
              <p>No recordings yet.</p>
            ) : (
              <p className="muted">{recordings.data.note}</p>
            )}
            {recordings.data.recordings.map((r) => (
              <RecordingCard
                key={r.recording_id}
                recording={r}
                onChange={(updated) =>
                  recordings.setData({
                    ...recordings.data!,
                    recordings: recordings.data!.recordings.map((x) => (x.recording_id === updated.recording_id ? updated : x)),
                  })
                }
              />
            ))}
          </>
        )}
      </section>
    </div>
  );
}
