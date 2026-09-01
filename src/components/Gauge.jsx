import { useEffect, useRef, useState } from "react";

/* ============================================================
   Gauge — a 240° SVG arc dial. Used for Basin Health (semantic
   good/warn/critical colors) and risk scores (score-driven color).
   The sweep animates in on mount via stroke-dashoffset transition.
   ============================================================ */

const SWEEP = 240; // degrees
const START = -210; // start angle so the sweep is centered at the bottom gap
const MIN_FRACTION = 0.03; // any score > 0 shows at least ~3% sweep so it never looks empty

function polar(cx, cy, r, angleDeg) {
  const a = ((angleDeg - 90) * Math.PI) / 180;
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
}

function arcPath(cx, cy, r, startDeg, endDeg) {
  const [x1, y1] = polar(cx, cy, r, startDeg);
  const [x2, y2] = polar(cx, cy, r, endDeg);
  const large = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2}`;
}

function colorFor(kind, value, color) {
  if (color) return color;
  if (kind === "health") {
    if (value >= 70) return "var(--status-good)";
    if (value >= 40) return "var(--status-warn)";
    return "var(--status-critical)";
  }
  // risk gauges: higher score = worse
  if (value >= 70) return "var(--status-critical)";
  if (value >= 40) return "var(--status-warn)";
  return "var(--status-good)";
}

/**
 * Gauge — 0-100 arc dial.
 * props:
 *  value: number|null (0-100)
 *  label: string
 *  level: string — text like "Good" / "High" / "Moderate"
 *  kind: "health" | "risk" — drives default color-by-value mapping
 *  color: optional explicit color override
 *  reasons: string[] — shown in an expandable "why" details block
 */
export default function Gauge({ value, label, level, kind = "risk", color, reasons }) {
  const size = 168;
  const cx = size / 2;
  const cy = size / 2 + 6;
  const r = 62;
  const stroke = 12;

  const hasValue = value != null && Number.isFinite(Number(value));
  const clamped = hasValue ? Math.max(0, Math.min(100, Number(value))) : 0;
  const trackPath = arcPath(cx, cy, r, START, START + SWEEP);
  const circumference = (SWEEP / 360) * 2 * Math.PI * r;

  // fraction of the arc to reveal — a nonzero score always shows a minimum
  // visible sweep so a legitimate low risk (e.g. flood 0-2) reads as a
  // near-empty gauge rather than a missing widget. Score 0 shows only the track.
  const fraction = clamped > 0 ? Math.max(clamped / 100, MIN_FRACTION) : 0;
  const target = circumference * (1 - fraction);

  const [dash, setDash] = useState(circumference); // start fully hidden (offset = full length)
  const raf = useRef(null);

  useEffect(() => {
    // start hidden, then animate to target on next frame so CSS transition kicks in
    setDash(circumference);
    raf.current = requestAnimationFrame(() => {
      raf.current = requestAnimationFrame(() => setDash(target));
    });
    return () => {
      if (raf.current) cancelAnimationFrame(raf.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, circumference]);

  const arcColor = colorFor(kind, clamped, color);

  return (
    <div className="gauge">
      <svg className="gauge-svg" viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${label} gauge`}>
        <path
          className="gauge-track"
          d={trackPath}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
        />
        {hasValue && clamped > 0 && (
          <path
            className="gauge-fill"
            d={trackPath}
            fill="none"
            strokeWidth={stroke}
            strokeLinecap="round"
            stroke={arcColor}
            style={{
              strokeDasharray: circumference,
              strokeDashoffset: Number.isFinite(dash) ? dash : target,
            }}
          />
        )}
        <text className="gauge-value" x={cx} y={cy - 4} textAnchor="middle">
          {hasValue ? Math.round(clamped) : "—"}
        </text>
        <text className="gauge-unit" x={cx} y={cy + 18} textAnchor="middle">
          {hasValue ? "/ 100" : "no data"}
        </text>
      </svg>
      <div className="gauge-label">{label}</div>
      {level && <div className="gauge-level" style={{ color: arcColor }}>{level}</div>}
      {!!reasons?.length && (
        <details className="gauge-why">
          <summary>Why?</summary>
          <ul>
            {reasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
