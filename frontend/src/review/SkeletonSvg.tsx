import { bonesFor, type DrawnPoint } from "./skeleton";

/**
 * Draws points and lines in the given viewBox. Seen points are solid dots,
 * inferred points are hollow dashed rings with dashed lines (check 8.4).
 * Unavailable points never reach this component.
 */
export function SkeletonSvg({
  points,
  viewBox,
  radius,
  className,
  label,
  testId,
}: {
  points: DrawnPoint[];
  viewBox: string;
  radius: number;
  className: string;
  label: string;
  testId: string;
}) {
  return (
    <svg className={className} viewBox={viewBox} preserveAspectRatio="xMidYMid meet" role="img" aria-label={label} data-testid={testId}>
      {bonesFor(points).map(({ a, b, inferred }) => (
        <line
          key={`${a.index}-${b.index}`}
          x1={a.x}
          y1={a.y}
          x2={b.x}
          y2={b.y}
          className={inferred ? "bone bone-inferred" : "bone bone-seen"}
          vectorEffect="non-scaling-stroke"
        />
      ))}
      {points.map((p) => (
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
      ))}
    </svg>
  );
}
