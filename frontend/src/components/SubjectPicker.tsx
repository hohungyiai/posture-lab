import { useEffect, useState } from "react";
import { media, type PeopleOnFrame, type RecordingView } from "../api";
import { messageOf } from "../useLoad";
import { Info, Problem } from "./Notice";

// Check 5.2: the coach picks the subject on a frame. Boxes are drawn over the
// frame and also listed as numbered buttons, so the choice does not rely on the picture.
export function SubjectPicker({ recording, onChosen }: { recording: RecordingView; onChosen: (r: RecordingView) => void }) {
  const total = recording.quality?.frames_decoded;
  const maxFrame = typeof total === "number" && total > 0 ? total - 1 : null;
  // Open on the first frame where several people were found, when Area A reports it.
  const [frame, setFrame] = useState(recording.intake.frames_with_several_people_indices?.[0] ?? 0);
  const [people, setPeople] = useState<PeopleOnFrame | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    let live = true;
    setPeople(null);
    setProblem(null);
    media
      .people(recording.recording_id, frame)
      .then((p) => live && setPeople(p))
      .catch((e) => live && setProblem(messageOf(e)));
    return () => {
      live = false;
    };
  }, [recording.recording_id, frame]);

  async function choose(personIndex: number) {
    setProblem(null);
    try {
      onChosen(await media.chooseSubject(recording.recording_id, frame, personIndex));
    } catch (e) {
      setProblem(messageOf(e));
    }
  }

  return (
    <div className="subject-picker" aria-label="Choose the athlete">
      <p>
        More than one person was found. Choose the athlete on a frame. Until you do, this recording cannot be reviewed.
      </p>
      {/* The recording's own scope note is shown on its card; only add a different one here. */}
      {people?.scope_note && people.scope_note !== recording.intake.scope_note && <Info>{people.scope_note}</Info>}

      <div className="frame-nav">
        <button type="button" onClick={() => setFrame(Math.max(0, frame - 10))} disabled={frame === 0}>
          Back 10 frames
        </button>
        <label htmlFor={`frame-${recording.recording_id}`}>Frame</label>
        <input
          id={`frame-${recording.recording_id}`}
          type="number"
          min={0}
          max={maxFrame ?? undefined}
          value={frame}
          onChange={(e) => setFrame(Math.max(0, Number(e.target.value) || 0))}
        />
        <button
          type="button"
          onClick={() => setFrame(maxFrame === null ? frame + 10 : Math.min(maxFrame, frame + 10))}
          disabled={maxFrame !== null && frame >= maxFrame}
        >
          Forward 10 frames
        </button>
        {maxFrame !== null && <span className="muted"> of {maxFrame + 1} frames</span>}
      </div>

      <div className="frame-wrap">
        <img
          src={media.frameUrl(recording.recording_id, frame)}
          alt={`Frame ${frame} of ${recording.original_filename}`}
          onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
        />
        {size && people && (
          <svg className="frame-boxes" viewBox={`0 0 ${size.w} ${size.h}`} aria-hidden="true">
            {people.people.map((p) => (
              <g key={p.person_index}>
                <rect
                  x={p.box_px.x0}
                  y={p.box_px.y0}
                  width={p.box_px.x1 - p.box_px.x0}
                  height={p.box_px.y1 - p.box_px.y0}
                />
                <text x={p.box_px.x0 + 6} y={p.box_px.y0 + 28}>
                  {p.person_index + 1}
                </text>
              </g>
            ))}
          </svg>
        )}
      </div>

      {people && people.people.length === 0 && <p>No one was found on this frame. Try another frame.</p>}
      {people && people.people.length > 0 && (
        <div>
          {people.people.map((p) => (
            <button key={p.person_index} type="button" onClick={() => choose(p.person_index)}>
              Person {p.person_index + 1} is the athlete
            </button>
          ))}
          {people.note && <p className="hint">{people.note}</p>}
        </div>
      )}
      <Problem>{problem}</Problem>
    </div>
  );
}
