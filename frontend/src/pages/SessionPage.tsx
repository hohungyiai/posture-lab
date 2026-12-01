import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { Info, Problem } from "../components/Notice";
import { AIM_LABEL, DATE_SOURCE_LABEL } from "../labels";
import { useLoad } from "../useLoad";

// Placeholder until the import and intake screens (Area B's next pull request).
export function SessionPage() {
  const { sessionId = "" } = useParams();
  const { data, problem } = useLoad(() => api.session(sessionId), [sessionId]);
  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return <p>Loading…</p>;
  return (
    <div>
      <p>
        <Link to={`/athletes/${data.participant_id}`}>Back to athlete</Link>
      </p>
      <h1>Session, date {data.session_date}</h1>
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
      <Info>Adding footage to a session comes in the next version of this screen.</Info>
    </div>
  );
}
