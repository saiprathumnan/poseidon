import { useEffect, useState } from "react";
import { api } from "../api.js";
import Gauge from "./Gauge.jsx";
import { fmtNum } from "./charts.jsx";

/* ============================================================
   BasinPanel — the Basin Intelligence card shown when a country
   is selected on the Living Water Globe. Health / flood / drought
   gauges, metric cards with sparklines, AI insights, source
   transparency and client-side export.
   ============================================================ */

const HEALTH_COLOR = {
  good: "var(--status-good)",
  warn: "var(--status-warn)",
  critical: "var(--status-critical)",
};
const HEALTH_LEVEL = { good: "Healthy", warn: "Stressed", critical: "Critical" };

const RANGES = [
  { label: "7D", days: 7 },
  { label: "30D", days: 30 },
  { label: "90D", days: 90 },
  { label: "1Y", days: 365 },
];
const DEFAULT_DAYS = 30;

function fmtTs(ts) {
  if (!ts) return "—";
  return String(ts).replace("T", " ").replace("+00:00", " UTC").slice(0, 19);
}

function fmtCoord(v) {
  return typeof v === "number" && Number.isFinite(v) ? v.toFixed(2) : "—";
}

/* Small inline sparkline — no axes, just the shape of the trend. */
function Sparkline({ series, color = "var(--cyan)" }) {
  const w = 120, h = 28, pad = 3;
  const values = (series ?? []).map((d) => Number(d?.value)).filter((v) => Number.isFinite(v));
  if (values.length < 2) {
    return (
      <svg className="sparkline" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="No trend data">
        <line x1={pad} y1={h / 2} x2={w - pad} y2={h / 2} className="sparkline-flat" />
      </svg>
    );
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const pts = values
    .map((v, i) => {
      const x = pad + (i / (values.length - 1)) * (w - 2 * pad);
      const y = h - pad - ((v - min) / range) * (h - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg className="sparkline" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Trend sparkline">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/* Directional change tag: ▲/▼/→ with sign-aware color. */
function ChangeTag({ pct, goodDirection = "up" }) {
  if (pct == null || !Number.isFinite(Number(pct))) return null;
  const v = Number(pct);
  const flat = Math.abs(v) < 0.05;
  const up = v > 0;
  const favorable = flat ? null : (up ? goodDirection === "up" : goodDirection === "down");
  const cls = flat ? "flat" : favorable ? "good" : "bad";
  return (
    <span className={`metric-change ${cls}`}>
      {flat ? "→" : up ? "▲" : "▼"} {Math.abs(v).toFixed(1)}%
    </span>
  );
}

function MetricCard({ icon, label, value, unit, change, sub, series }) {
  const hasValue = value != null && Number.isFinite(Number(value));
  return (
    <div className="kpi glass floaty metric-card">
      <span className="kpi-label">{icon} {label}</span>
      <span className="kpi-value">
        {hasValue ? fmtNum(Number(value)) : "—"}
        {hasValue && unit ? <span className="metric-unit">{unit}</span> : null}
      </span>
      <div className="metric-subrow">
        {change !== undefined ? <ChangeTag pct={change} /> : null}
        {sub && <span className="kpi-sub">{sub}</span>}
      </div>
      {series !== undefined && <Sparkline series={series} />}
    </div>
  );
}

function BasinSkeleton() {
  return (
    <div className="basin-skeleton">
      <div className="gauge-row">
        <div className="skeleton skeleton-gauge" />
        <div className="skeleton skeleton-gauge" />
        <div className="skeleton skeleton-gauge" />
      </div>
      <div className="metric-grid">
        {Array.from({ length: 5 }).map((_, i) => (
          <div className="skeleton skeleton-card" key={i} />
        ))}
      </div>
      <div className="skeleton skeleton-block" />
    </div>
  );
}

function SourcesFooter({ sources }) {
  if (!sources) return null;
  const pct = Math.round((sources.confidence ?? 0) * 100);
  const hasAny = sources.internal?.length || sources.external?.length;
  return (
    <div className="basin-sources">
      <div className="panel-title">⛁ Data Sources & Confidence</div>
      <div className="source-rows">
        {(sources.internal ?? []).map((s, i) => (
          <div className="source-row" key={`int-${i}`}>
            <span className="badge live">Internal</span>
            <span className="source-detail">{String(s)}</span>
          </div>
        ))}
        {(sources.external ?? []).map((s, i) => (
          <div className="source-row" key={`ext-${i}`}>
            <span className="badge critical">External</span>
            <span className="source-detail">
              <b>{s?.name ?? "Unknown"}</b>{s?.detail ? ` — ${s.detail}` : ""}
              {s?.estimated && <em className="estimated-tag"> · estimated</em>}
            </span>
            <span className="source-ts">{fmtTs(s?.fetched_at)}</span>
          </div>
        ))}
        {!hasAny && <p className="row-note">No source lineage recorded for this basin.</p>}
      </div>
      <div className="confidence-row">
        <span>Confidence</span>
        <span className="confidence-bar"><i style={{ width: `${pct}%` }} /></span>
        <span className="confidence-pct">{pct}%</span>
        <span className="source-ts">{fmtTs(sources.generated_at)}</span>
      </div>
    </div>
  );
}

function downloadBlob(content, filename, type) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function exportCSV(basin) {
  const rows = [["section", "key", "date", "value"]];
  Object.entries(basin.metrics ?? {}).forEach(([k, v]) => rows.push(["metric", k, "", v]));
  Object.entries(basin.series ?? {}).forEach(([name, pts]) =>
    (pts ?? []).forEach((p) => rows.push(["series", name, p?.date ?? "", p?.value ?? ""]))
  );
  const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
  downloadBlob(csv, `${basin.location?.name ?? "basin"}.csv`, "text/csv");
}

function exportJSON(basin) {
  downloadBlob(JSON.stringify(basin, null, 2), `${basin.location?.name ?? "basin"}.json`, "application/json");
}

export default function BasinPanel({ name, lat, lng, onClose }) {
  const [basin, setBasin] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [days, setDays] = useState(DEFAULT_DAYS);

  async function load(rangeDays = days) {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getBasin(name, lat, lng, rangeDays);
      setBasin(res);
    } catch (e) {
      let path = "/api/basin";
      try {
        if (e.url) path = new URL(e.url).pathname;
      } catch { /* keep default path */ }
      const status = e.status ?? "network error";
      const detail = e.detail || e.message || "unreachable";
      setError({
        message: e.detail || e.message || "Failed to load basin intelligence.",
        debug: `GET ${path} ${status} — ${detail}`,
      });
    } finally {
      setLoading(false);
    }
  }

  // Switching countries clears prior data so the skeleton shows; a range
  // change keeps the existing panel and only refreshes series in place.
  useEffect(() => {
    setBasin(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name, lat, lng]);

  useEffect(() => {
    load(days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [name, lat, lng, days]);

  const metrics = basin?.metrics ?? {};
  const series = basin?.series ?? {};
  const health = basin?.health ?? {};
  const flood = basin?.flood ?? {};
  const drought = basin?.drought ?? {};

  return (
    <section className="glass panel basin-panel dash-enter">
      <div className="basin-header">
        <div>
          <div className="basin-title">{name ?? "Unknown basin"}</div>
          <div className="basin-coords">{fmtCoord(lat)}°, {fmtCoord(lng)}°</div>
        </div>
        <button className="basin-close" onClick={onClose} aria-label="Close basin panel">✕</button>
      </div>

      <div className="basin-ranges" role="group" aria-label="Time range">
        {RANGES.map((r) => (
          <button
            key={r.days}
            className={`chip range-chip${days === r.days ? " active" : ""}`}
            aria-pressed={days === r.days}
            onClick={() => setDays(r.days)}
          >
            {r.label}
          </button>
        ))}
      </div>

      {loading && !basin && <BasinSkeleton />}

      {error && (
        <div className="basin-error">
          <p className="msg-error">{error.message}</p>
          <p className="basin-error-debug">{error.debug}</p>
          <button className="chip" onClick={() => load(days)}><span className="dot" />Retry</button>
        </div>
      )}

      {!error && basin && (
        <>
          <div className="gauge-row">
            <Gauge
              value={health.score}
              label="Basin Health"
              level={HEALTH_LEVEL[health.color] ?? "—"}
              kind="health"
              color={HEALTH_COLOR[health.color]}
            />
            <Gauge
              value={flood.score}
              label="Flood Risk"
              level={flood.level ?? "—"}
              kind="risk"
              reasons={flood.reasons}
            />
            <Gauge
              value={drought.score}
              label="Drought Risk"
              level={drought.level ?? "—"}
              kind="risk"
              reasons={drought.reasons}
            />
          </div>

          <div className="metric-grid">
            <MetricCard
              icon="🌧" label="Rain (7d)"
              value={metrics.rain_7d} unit="mm"
              change={metrics.rain_change_pct}
              sub={`30d: ${metrics.rain_30d != null ? fmtNum(metrics.rain_30d) + "mm" : "—"} · ${metrics.dry_day_streak != null ? metrics.dry_day_streak + "d dry streak" : "—"}`}
              series={series.rainfall}
            />
            <MetricCard
              icon="💧" label="Soil Wetness"
              value={metrics.soil_wetness}
              sub={`0–1 root-zone index${metrics.soil_trend ? ` · Trend: ${metrics.soil_trend}` : ""}`}
              series={series.soil}
            />
            <MetricCard
              icon="🌡" label="Temperature"
              value={metrics.temp_latest} unit="°C"
              sub={metrics.temp_anomaly != null ? `${metrics.temp_anomaly > 0 ? "+" : ""}${fmtNum(metrics.temp_anomaly)}°C anomaly` : undefined}
              series={series.temperature}
            />
            <MetricCard
              icon="☁" label="Humidity"
              value={metrics.humidity_latest} unit="%"
            />
            <MetricCard
              icon="🌱" label="Evapotranspiration"
              value={metrics.et_latest} unit="mm"
            />
          </div>

          <div className="basin-insights">
            <div className="panel-title">◈ AI Insights</div>
            {basin.insights?.length ? (
              <div className="insight-rows">
                {basin.insights.map((ins, i) => {
                  const pct = Math.round((ins.confidence ?? 0) * 100);
                  return (
                    <div className="basin-insight-row" key={i}>
                      <p>{ins.text}</p>
                      <div className="confidence-row small">
                        <span className="confidence-bar"><i style={{ width: `${pct}%` }} /></span>
                        <span className="confidence-pct">{pct}%</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="row-note">No insights generated for this basin.</p>
            )}
          </div>

          <SourcesFooter sources={basin.sources} />

          <div className="basin-export">
            <button className="chip" onClick={() => exportCSV(basin)}><span className="dot" />Export CSV</button>
            <button className="chip" onClick={() => exportJSON(basin)}><span className="dot" />Export JSON</button>
          </div>
        </>
      )}
    </section>
  );
}
