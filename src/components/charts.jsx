import { useState } from "react";

/* ============================================================
   Custom SVG charts — no chart library, everything hand-built.
   Palette (validated for the dark surface): see --chart-* tokens.
   ============================================================ */

export const CHART_COLORS = [
  "#0284c7", "#d97706", "#8b5cf6", "#059669", "#f43f5e", "#0d9488",
];

export function fmtNum(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v);
  const abs = Math.abs(n);
  if (abs >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B";
  if (abs >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  if (abs >= 1e4) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  if (Number.isInteger(n)) return n.toLocaleString();
  return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function Tooltip({ tip }) {
  if (!tip) return null;
  return (
    <div className="chart-tooltip" style={{ left: tip.x, top: tip.y }}>
      {tip.label}
      <b>{tip.value}</b>
    </div>
  );
}

/* ------------------------------------------------------------
   Horizontal ranking bar chart.
   data: [{ label, value }] — single series, sorted by caller.
   Bars fill like water tanks (scaleX animation, staggered).
   ------------------------------------------------------------ */
export function BarChart({ data, color = CHART_COLORS[0] }) {
  const [tip, setTip] = useState(null);
  const [hovered, setHovered] = useState(-1);

  if (!data?.length) return null;

  const labelW = 132;
  const valueW = 62;
  const rowH = 30;
  const barH = 14;
  const width = 560;
  const height = data.length * rowH + 6;
  const plotW = width - labelW - valueW;
  const max = Math.max(...data.map((d) => Math.abs(d.value)), 1e-9);

  return (
    <div style={{ position: "relative" }}>
      <svg
        className={`chart-svg${hovered >= 0 ? " dimmed" : ""}`}
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Ranking bar chart"
      >
        {data.map((d, i) => {
          const w = Math.max((Math.abs(d.value) / max) * plotW, 3);
          const y = i * rowH + (rowH - barH) / 2;
          // rounded data-end only; flat edge anchored at the baseline
          const r = Math.min(4, w / 2);
          const path = `M ${labelW} ${y}
            h ${w - r} a ${r} ${r} 0 0 1 ${r} ${r}
            v ${barH - 2 * r} a ${r} ${r} 0 0 1 ${-r} ${r}
            h ${-(w - r)} z`;
          return (
            <g
              key={i}
              onMouseMove={(e) => {
                setHovered(i);
                setTip({ x: e.clientX, y: e.clientY, label: d.label, value: fmtNum(d.value) });
              }}
              onMouseLeave={() => { setHovered(-1); setTip(null); }}
            >
              {/* generous hit target */}
              <rect x="0" y={i * rowH} width={width} height={rowH} fill="transparent" />
              <text
                className="chart-cat-label"
                x={labelW - 10}
                y={y + barH / 2 + 4}
                textAnchor="end"
              >
                {d.label.length > 18 ? d.label.slice(0, 17) + "…" : d.label}
              </text>
              <path
                className={`chart-bar${hovered === i ? " hovered" : ""}`}
                d={path}
                fill={color}
                style={{ animationDelay: `${i * 55}ms`, transformOrigin: `${labelW}px 0` }}
              />
              <text
                className="chart-value-label"
                x={labelW + w + 8}
                y={y + barH / 2 + 4}
              >
                {fmtNum(d.value)}
              </text>
            </g>
          );
        })}
      </svg>
      <Tooltip tip={tip} />
    </div>
  );
}

/* ------------------------------------------------------------
   Line chart — draws smoothly like a river.
   data: [{ label, value }] in x order.
   ------------------------------------------------------------ */
export function LineChart({ data, color = CHART_COLORS[0] }) {
  const [tip, setTip] = useState(null);
  const [hoverIdx, setHoverIdx] = useState(-1);

  if (!data?.length) return null;

  const width = 560;
  const height = 240;
  const pad = { l: 52, r: 18, t: 14, b: 30 };
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;

  const values = data.map((d) => d.value);
  const min = Math.min(...values, 0);
  const max = Math.max(...values);
  const range = max - min || 1;

  const px = (i) => pad.l + (data.length === 1 ? plotW / 2 : (i / (data.length - 1)) * plotW);
  const py = (v) => pad.t + plotH - ((v - min) / range) * plotH;

  // monotone-ish smooth path via Catmull-Rom → bezier
  let path = `M ${px(0)} ${py(values[0])}`;
  for (let i = 0; i < data.length - 1; i++) {
    const x0 = px(Math.max(i - 1, 0)), y0 = py(values[Math.max(i - 1, 0)]);
    const x1 = px(i), y1 = py(values[i]);
    const x2 = px(i + 1), y2 = py(values[i + 1]);
    const x3 = px(Math.min(i + 2, data.length - 1)), y3 = py(values[Math.min(i + 2, data.length - 1)]);
    const c1x = x1 + (x2 - x0) / 6, c1y = y1 + (y2 - y0) / 6;
    const c2x = x2 - (x3 - x1) / 6, c2y = y2 - (y3 - y1) / 6;
    path += ` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${x2} ${y2}`;
  }

  const areaPath = `${path} L ${px(data.length - 1)} ${pad.t + plotH} L ${px(0)} ${pad.t + plotH} Z`;

  const gridYs = [0, 0.5, 1].map((f) => pad.t + plotH * f);
  const maxTicks = Math.min(data.length, 6);
  const tickEvery = Math.max(1, Math.ceil(data.length / maxTicks));

  function onMove(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * width;
    let best = 0, bestD = Infinity;
    for (let i = 0; i < data.length; i++) {
      const d = Math.abs(px(i) - relX);
      if (d < bestD) { bestD = d; best = i; }
    }
    setHoverIdx(best);
    setTip({ x: e.clientX, y: e.clientY, label: String(data[best].label), value: fmtNum(data[best].value) });
  }

  return (
    <div style={{ position: "relative" }}>
      <svg
        className="chart-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Trend line chart"
        onMouseMove={onMove}
        onMouseLeave={() => { setHoverIdx(-1); setTip(null); }}
      >
        {gridYs.map((y, i) => (
          <line key={i} className="chart-grid-line" x1={pad.l} x2={width - pad.r} y1={y} y2={y} />
        ))}
        <text className="chart-axis-text" x={pad.l - 8} y={pad.t + 4} textAnchor="end">{fmtNum(max)}</text>
        <text className="chart-axis-text" x={pad.l - 8} y={pad.t + plotH + 4} textAnchor="end">{fmtNum(min)}</text>

        {data.map((d, i) =>
          i % tickEvery === 0 ? (
            <text key={i} className="chart-axis-text" x={px(i)} y={height - 8} textAnchor="middle">
              {String(d.label).length > 8 ? String(d.label).slice(0, 7) + "…" : d.label}
            </text>
          ) : null
        )}

        <path className="chart-area-fill" d={areaPath} fill={color} />
        <path
          className="chart-line-path"
          d={path}
          stroke={color}
          pathLength="1"
          style={{
            strokeDasharray: 1,
            strokeDashoffset: 1,
            animation: "line-draw 1.4s cubic-bezier(0.25,0.8,0.3,1) forwards",
          }}
        />
        <style>{`@keyframes line-draw { to { stroke-dashoffset: 0; } }`}</style>

        {hoverIdx >= 0 && (
          <g>
            <line
              className="chart-grid-line"
              x1={px(hoverIdx)} x2={px(hoverIdx)} y1={pad.t} y2={pad.t + plotH}
              style={{ stroke: "rgba(94,202,255,0.3)" }}
            />
            <circle cx={px(hoverIdx)} cy={py(values[hoverIdx])} r="5"
              fill={color} stroke="#0a1828" strokeWidth="2" />
          </g>
        )}
      </svg>
      <Tooltip tip={tip} />
    </div>
  );
}

/* ------------------------------------------------------------
   Radar chart — multi-dimension comparison (2–3 series).
   series: [{name, values[]}], axes: [labels], max: scale top.
   ------------------------------------------------------------ */
export function RadarChart({ axes, series, max = 5 }) {
  const [tip, setTip] = useState(null);
  if (!axes?.length || !series?.length) return null;

  const size = 340;
  const cx = size / 2, cy = size / 2 + 6;
  const R = 108;
  const n = axes.length;

  const angle = (i) => (Math.PI * 2 * i) / n - Math.PI / 2;
  const pt = (i, v) => [
    cx + Math.cos(angle(i)) * R * (v / max),
    cy + Math.sin(angle(i)) * R * (v / max),
  ];

  const ringPath = (f) =>
    axes.map((_, i) => pt(i, max * f).join(",")).join(" ");

  return (
    <div style={{ position: "relative" }}>
      <svg className="chart-svg" viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Radar comparison chart">
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <polygon key={f} points={ringPath(f)} fill="none" className="chart-grid-line" />
        ))}
        {axes.map((label, i) => {
          const [x, y] = pt(i, max);
          const [lx, ly] = pt(i, max * 1.22);
          return (
            <g key={i}>
              <line x1={cx} y1={cy} x2={x} y2={y} className="chart-grid-line" />
              <text
                className="chart-axis-text"
                x={lx} y={ly}
                textAnchor={Math.abs(lx - cx) < 12 ? "middle" : lx > cx ? "start" : "end"}
                dominantBaseline="middle"
              >
                {label.length > 16 ? label.slice(0, 15) + "…" : label}
              </text>
            </g>
          );
        })}
        {series.slice(0, 3).map((s, si) => {
          const color = CHART_COLORS[si];
          const pts = s.values.map((v, i) => pt(i, Math.min(v ?? 0, max)));
          return (
            <g key={s.name}>
              <polygon
                points={pts.map((p) => p.join(",")).join(" ")}
                fill={color} fillOpacity="0.14"
                stroke={color} strokeWidth="2" strokeLinejoin="round"
              />
              {pts.map(([x, y], i) => (
                <circle
                  key={i} cx={x} cy={y} r="4.5" fill={color}
                  stroke="#0a1828" strokeWidth="1.5"
                  onMouseMove={(e) => setTip({
                    x: e.clientX, y: e.clientY,
                    label: `${s.name} — ${axes[i]}`, value: fmtNum(s.values[i]),
                  })}
                  onMouseLeave={() => setTip(null)}
                />
              ))}
            </g>
          );
        })}
      </svg>
      {/* legend: identity never rides on color alone */}
      <div className="radar-legend">
        {series.slice(0, 3).map((s, si) => (
          <span key={s.name}>
            <i style={{ background: CHART_COLORS[si] }} />{s.name}
          </span>
        ))}
      </div>
      <Tooltip tip={tip} />
    </div>
  );
}

/* ------------------------------------------------------------
   KPI tile — the hero-number form for single-value answers.
   ------------------------------------------------------------ */
export function KpiTile({ label, value, sub }) {
  return (
    <div className="kpi glass floaty">
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{typeof value === "number" ? fmtNum(value) : value}</span>
      {sub && <span className="kpi-sub">{sub}</span>}
    </div>
  );
}
