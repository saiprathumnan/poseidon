import { useMemo } from "react";
import { BarChart, LineChart, RadarChart, KpiTile, fmtNum } from "./charts.jsx";
import { buildDashboard, parseSummary, classifyColumns, isNumeric, stripMd } from "../lib/analyze.js";

/** Source transparency: internal vs external vs estimated, with confidence. */
function SourcePanel({ sources }) {
  if (!sources) return null;
  const pct = Math.round((sources.confidence ?? 0) * 100);
  return (
    <section className="glass panel span-12">
      <div className="panel-title">⛁ Data Sources & Confidence</div>
      <div className="source-rows">
        {(sources.internal ?? []).map((s) => (
          <div className="source-row" key={s}>
            <span className="badge live">Internal</span>
            <span className="source-detail">{s.replace("data/", "").replace(".csv", "")}</span>
          </div>
        ))}
        {(sources.external ?? []).map((s, i) => (
          <div className="source-row" key={i}>
            <span className="badge critical">External</span>
            <span className="source-detail">
              <b>{s.name}</b> — {s.detail}
              {s.estimated && <em className="estimated-tag"> · estimated</em>}
            </span>
          </div>
        ))}
        {!(sources.internal?.length || sources.external?.length) && (
          <p className="row-note">No table lineage recorded for this answer.</p>
        )}
      </div>
      <div className="confidence-row">
        <span>Confidence</span>
        <span className="confidence-bar"><i style={{ width: `${pct}%` }} /></span>
        <span className="confidence-pct">{pct}%</span>
        <span className="source-ts">{String(sources.generated_at ?? "").replace("T", " ").replace("+00:00", " UTC")}</span>
      </div>
    </section>
  );
}

function MdText({ text }) {
  // minimal renderer: **bold** only, everything else plain
  const parts = String(text ?? "").split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("**") && p.endsWith("**") ? (
          <strong key={i}>{p.slice(2, -2)}</strong>
        ) : (
          <span key={i}>{p}</span>
        )
      )}
    </>
  );
}

function ResultTable({ columns, rows }) {
  const { numeric } = classifyColumns(columns, rows);
  const numSet = new Set(numeric);
  const shown = rows.slice(0, 50);
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c} className={numSet.has(c) ? "num" : ""}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((row, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td key={c} className={numSet.has(c) ? "num" : ""}>
                  {isNumeric(row[c]) ? fmtNum(Number(String(row[c]).replace(/,/g, ""))) : String(row[c] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 50 && (
        <p className="row-note">Showing first 50 of {rows.length} rows.</p>
      )}
    </div>
  );
}

const INSIGHT_ICONS = { insight: "◈", alert: "▲", opportunity: "↗" };

/**
 * The context-aware analysis dashboard: KPI tiles, the inferred chart
 * form, insight cards, evidence (SQL), the data, and recommendations.
 */
const DEFAULT_WIDGETS = [
  "summary", "kpis", "insights", "chart", "table", "sources", "recommendations", "followups",
];

export default function Dashboard({ analysis, onAsk }) {
  const { question, response } = analysis;
  const { rows, columns, sql, summary, attempts, plan, sources } = response;

  const spec = useMemo(
    () => buildDashboard(columns ?? [], rows ?? []),
    [columns, rows]
  );
  const narrative = useMemo(() => parseSummary(summary), [summary]);

  const analytics = plan?.analytics ?? {};
  const widgets = plan?.widgets?.length ? plan.widgets : DEFAULT_WIDGETS;
  const kpis = analytics.kpis ?? spec.kpis; // Python-computed KPIs win
  const hasData = !!rows?.length;

  const followUps = useMemo(() => {
    const list = [];
    if (plan?.intent === "comparison") list.push("Which sites drive this difference?");
    if (spec.chart?.type === "bar") list.push("How has this changed over time?");
    if (spec.chart?.type === "line") list.push("Which entries drive this trend?");
    list.push("Which sites carry the highest risk?", "Summarize this for an executive briefing");
    return [...new Set(list)].slice(0, 3);
  }, [spec, plan]);

  /* The widget registry: the planner decides what appears, and in what order. */
  const registry = {
    summary: () =>
      narrative.executive && (
        <section className="glass panel span-12" key="summary">
          <div className="panel-title">◈ Executive Summary</div>
          <p className="msg-summary"><MdText text={narrative.executive} /></p>
        </section>
      ),

    kpis: () =>
      kpis.map((k, i) => (
        <div className={kpis.length <= 2 ? "span-6" : kpis.length === 4 ? "span-3" : "span-4"} key={`kpi-${i}`}>
          <KpiTile label={k.label} value={k.value} sub={k.sub} />
        </div>
      )),

    insights: () =>
      spec.insights.map((ins, i) => (
        <section className={`glass floaty insight ${ins.kind} span-4`} key={`ins-${i}`}>
          <div className="insight-icon">{INSIGHT_ICONS[ins.kind] ?? "◈"}</div>
          <div>
            <h4>{ins.title}</h4>
            <p>{ins.body}</p>
          </div>
        </section>
      )),

    radar: () =>
      analytics.radar && (
        <section className="glass panel span-6" key="radar">
          <div className="panel-title">◇ Risk Profile Comparison</div>
          <RadarChart
            axes={analytics.radar.axes}
            series={analytics.radar.series}
            max={analytics.radar.max}
          />
        </section>
      ),

    chart: () =>
      spec.chart && (
        <section className={`glass panel ${analytics.radar && widgets.includes("radar") ? "span-6" : "span-12"}`} key="chart">
          <div className="panel-title">∿ {spec.chart.title}</div>
          {spec.chart.type === "bar" ? (
            <BarChart data={spec.chart.data} />
          ) : (
            <LineChart data={spec.chart.data} />
          )}
        </section>
      ),

    distribution: () =>
      analytics.distribution && (
        <section className="glass panel span-12" key="distribution">
          <div className="panel-title">▥ {analytics.distribution.title}</div>
          <BarChart data={analytics.distribution.data} color="#0d9488" />
        </section>
      ),

    table: () =>
      hasData && spec.showTable && (
        <section className="glass panel span-12" key="table">
          <div className="panel-title">▤ Underlying Data</div>
          <ResultTable columns={columns} rows={rows} />
        </section>
      ),

    sources: () => <SourcePanel sources={sources} key="sources" />,

    recommendations: () =>
      narrative.recommendations.length > 0 && (
        <section className="glass panel span-12" key="recs">
          <div className="panel-title">↗ Recommended Actions</div>
          <div className="rec-list">
            {narrative.recommendations.map((r, i) => (
              <div className="rec" key={i}>
                <span className="rec-num">{String(i + 1).padStart(2, "0")}</span>
                <div>
                  {r.title && <b>{stripMd(r.title)}</b>}
                  <span><MdText text={r.body} /></span>
                </div>
              </div>
            ))}
          </div>
        </section>
      ),

    followups: () => (
      <section className="span-12" key="followups">
        <div className="panel-title">◌ Continue the Analysis</div>
        <div className="followups">
          {followUps.map((f) => (
            <button className="chip" key={f} onClick={() => onAsk(f)}>
              <span className="dot" />{f}
            </button>
          ))}
        </div>
      </section>
    ),
  };

  return (
    <div className="dash-enter" key={analysis.id}>
      <div className="dash-header">
        <div className="dash-question">{question}</div>
        <div className="dash-meta">
          {plan?.intent ? `${plan.intent} · ` : ""}
          {attempts?.length ? `${attempts.length} pass${attempts.length > 1 ? "es" : ""} · ` : ""}
          {hasData ? `${rows.length} rows` : "narrative"}
        </div>
      </div>

      <div className="dash-grid">
        {widgets.map((w) => registry[w]?.())}

        {/* Evidence is always available, planner or not */}
        {sql && (
          <details className="glass panel span-12 evidence">
            <summary>
              <div className="panel-title">≡ Evidence — Generated SQL</div>
            </summary>
            <pre className="evidence-sql">{sql}</pre>
            {attempts?.some((a) => a.error) && (
              <p className="row-note">
                {attempts.filter((a) => a.error).length} earlier attempt(s) were rejected by the
                SQL guard or failed, then self-corrected.
              </p>
            )}
          </details>
        )}
      </div>
    </div>
  );
}
