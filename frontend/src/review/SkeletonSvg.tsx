import type React from "react";
import { bonesFor, type DrawnPoint } from "./skeleton";

/**
 * Draws points and lines in the given viewBox. Seen points are solid dots,
 * inferred points are hollow dashed rings with dashed lines (check 8.4).
 * Points the coach moved are squares, and lines touching them are dotted yellow.
 * Unavailable points never reach this component.
 */
export function SkeletonSvg({
  points,
  viewBox,
  radius,
  className,
  label,
  testId,
  onPick,
}: {
  points: DrawnPoint[];
  viewBox: string;
  radius: number;
  className: string;
  label: string;
  testId: string;
  /** When set, a click on the drawing reports the position in viewBox units. */
  onPick?: (x: number, y: number) => void;
}) {
  function pick(e: React.MouseEvent<SVGSVGElement>) {
    if (!onPick) return;
    const svg = e.currentTarget;
    const ctm = svg.getScreenCTM?.();
    if (!ctm || !svg.createSVGPoint) return;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(ctm.inverse());
    onPick(p.x, p.y);
  }
  return (
    <svg
      className={onPick ? `${className} picking` : className}
      viewBox={viewBox}
      preserveAspectRatio="xMidYMid meet"
      role="img"
      aria-label={label}
      data-testid={testId}
      onClick={pick}
    >
      {bonesFor(points).map(({ a, b, inferred, moved }) => (
        <line
          key={`${a.index}-${b.index}`}
          x1={a.x}
          y1={a.y}
          x2={b.x}
          y2={b.y}
          // A line touching a coach-moved point is not the model's: drawn in the moved style.
          className={moved ? "bone bone-moved" : inferred ? "bone bone-inferred" : "bone bone-seen"}
          data-moved={moved ? "true" : undefined}
          vectorEffect="non-scaling-stroke"
        />
      ))}
      {points.map((p) =>
        p.moved ? (
          <rect
            key={p.index}
            x={p.x - radius}
            y={p.y - radius}
            width={radius * 2}
            height={radius * 2}
            className="point point-moved"
            data-status={p.status}
            data-index={p.index}
            data-moved="true"
            vectorEffect="non-scaling-stroke"
          />
        ) : (
        <circle
          key={p.index}
          cx={p.x}
          cy={p.y}
          r={radius}
          className={`point point-${p.status}`}
          data-status={p.status}
          data-index={p.index}
          vectorEffect="non-scaling-stroke"
        />
        ),
      )}
    </svg>
  );
}
