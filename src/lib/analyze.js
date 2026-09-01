/* ============================================================
   Turns a raw engine response (sql, rows, columns, summary) into
   a dashboard spec: KPIs, the right chart form, insights, and the
   parsed narrative. The dashboard is inferred from the shape of
   the data — every question yields a different layout.
   ============================================================ */

const TIME_RE = /^(year|yr|date|month|day|week|quarter|period|time|ts|timestamp)s?$/i;

export function isNumeric(v) {
  if (v === null || v === undefined || v === "") return false;
  if (typeof v === "number") return Number.isFinite(v);
  if (typeof v === "string") {
    const n = Number(v.replace(/,/g, ""));
    return Number.isFinite(n) && v.trim() !== "";
  }
  return false;
}

export function toNum(v) {
  if (typeof v === "number") return v;
  return Number(String(v).replace(/,/g, ""));
}

export function classifyColumns(columns, rows) {
  const numeric = [];
  const text = [];
  let timeLike = null;

  for (const col of columns) {
    const sample = rows.map((r) => r[col]).filter((v) => v !== null && v !== undefined && v !== "");
    const allNum = sample.length > 0 && sample.every(isNumeric);
    if (TIME_RE.test(col)) {
      timeLike = col;
      if (allNum) numeric.push(col);
      else text.push(col);
    } else if (allNum) {
      numeric.push(col);
    } else {
      text.push(col);
    }
  }
  return { numeric, text, timeLike };
}

function titleize(col) {
  return String(col)
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * Build the dashboard spec from the result set.
 * Returns { kpis, chart, insights, showTable }.
 */
export function buildDashboard(columns, rows) {
  const spec = { kpis: [], chart: null, insights: [], showTable: false };
  if (!columns?.length || !rows?.length) return spec;

  const { numeric, text, timeLike } = classifyColumns(columns, rows);
  // prefer a non-time numeric measure when one exists
  const measure = numeric.find((c) => c !== timeLike) ?? numeric[0];
  const dimension = timeLike && text.includes(timeLike) ? timeLike : text[0];

  /* --- Single row → hero KPIs, one per numeric column --- */
  if (rows.length === 1) {
    const row = rows[0];
    for (const col of columns.slice(0, 4)) {
      spec.kpis.push({
        label: titleize(col),
        value: isNumeric(row[col]) ? toNum(row[col]) : String(row[col] ?? "—"),
      });
    }
    return spec;
  }

  /* --- Time-like dimension + measure → trend line --- */
  const timeDim = timeLike ?? null;
  if (timeDim && measure && measure !== timeDim && rows.length > 2) {
    const data = rows
      .map((r) => ({ label: r[timeDim], value: toNum(r[measure]) }))
      .filter((d) => Number.isFinite(d.value));
    data.sort((a, b) => (a.label > b.label ? 1 : -1));
    if (data.length > 2) {
      spec.chart = { type: "line", data, title: `${titleize(measure)} over ${titleize(timeDim)}` };
      addTrendInsights(spec, data, measure);
      spec.showTable = rows.length > 3;
      return spec;
    }
  }

  /* --- Category + measure → ranking bars --- */
  if (dimension && measure) {
    let data = rows
      .map((r) => ({ label: String(r[dimension] ?? "—"), value: toNum(r[measure]) }))
      .filter((d) => Number.isFinite(d.value))
      .sort((a, b) => b.value - a.value);

    if (data.length > 12) {
      const rest = data.slice(11);
      data = data.slice(0, 11);
      data.push({ label: `Other (${rest.length})`, value: rest.reduce((s, d) => s + d.value, 0) });
    }

    if (data.length >= 2) {
      spec.chart = { type: "bar", data, title: `${titleize(measure)} by ${titleize(dimension)}` };
      addRankingInsights(spec, data, measure, dimension, rows.length);
      spec.kpis = rankingKpis(data, measure, rows.length);
      spec.showTable = true;
      return spec;
    }
  }

  /* --- Fallback: table only --- */
  spec.showTable = true;
  spec.insights.push({
    kind: "insight",
    title: "Result Set",
    body: `${rows.length} rows across ${columns.length} columns returned for this query.`,
  });
  return spec;
}

const AVG_LIKE = /avg|average|mean|rate|ratio|pct|percent|score|risk|index/i;

function rankingKpis(data, measure, totalRows) {
  const total = data.reduce((s, d) => s + d.value, 0);
  const top = data[0];
  // summing averages/scores is meaningless — report the mean instead
  const avgLike = AVG_LIKE.test(measure);
  const aggregate = avgLike
    ? { label: `Mean ${titleize(measure)}`, value: total / data.length }
    : { label: `Combined ${titleize(measure)}`, value: total };
  return [
    { label: `Top — ${titleize(measure)}`, value: top.label, sub: `${fmtShort(top.value)}` },
    { ...aggregate, sub: `across ${totalRows} rows` },
    { label: "Entries", value: totalRows, sub: "in this result" },
  ];
}

function addRankingInsights(spec, data, measure, dimension, totalRows) {
  const total = data.reduce((s, d) => s + Math.max(d.value, 0), 0);
  const top = data[0];
  const avgLike = AVG_LIKE.test(measure);
  const share = !avgLike && total > 0 ? Math.round((top.value / total) * 100) : null;
  const mean = total / data.length;

  spec.insights.push({
    kind: "insight",
    title: "Key Insight",
    body:
      `${top.label} ranks highest on ${titleize(measure).toLowerCase()}` +
      (share !== null
        ? ` — ${share}% of the combined total across ${totalRows} entries.`
        : avgLike
          ? ` at ${fmtShort(top.value)}, versus a mean of ${fmtShort(mean)} across ${data.length} entries.`
          : "."),
  });

  if (share !== null && share >= 40 && data.length > 2) {
    spec.insights.push({
      kind: "alert",
      title: "Concentration Alert",
      body: `Exposure is concentrated: a single ${titleize(dimension).toLowerCase()} accounts for ${share}% of the total.`,
    });
  }

  if (data.length >= 3) {
    const bottom = data[data.length - 1].label.startsWith("Other")
      ? data[data.length - 2]
      : data[data.length - 1];
    spec.insights.push({
      kind: "opportunity",
      title: "Range",
      body: `Values span from ${fmtShort(bottom.value)} (${bottom.label}) to ${fmtShort(top.value)} (${top.label}).`,
    });
  }
}

function addTrendInsights(spec, data, measure) {
  const first = data[0], last = data[data.length - 1];
  const delta = last.value - first.value;
  const pct = first.value !== 0 ? Math.round((delta / Math.abs(first.value)) * 100) : null;
  const dir = delta > 0 ? "increased" : delta < 0 ? "decreased" : "held steady";

  spec.insights.push({
    kind: delta > 0 ? "alert" : "insight",
    title: "Trend",
    body:
      `${titleize(measure)} ${dir}` +
      (pct !== null ? ` ${Math.abs(pct)}%` : "") +
      ` between ${first.label} and ${last.label} (${fmtShort(first.value)} → ${fmtShort(last.value)}).`,
  });
}

function fmtShort(n) {
  const abs = Math.abs(n);
  if (abs >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B";
  if (abs >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  if (abs >= 1e4) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  return Number.isInteger(n) ? n.toLocaleString() : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

/* ============================================================
   Narrative parsing — splits the engine's markdown-ish summary
   into an executive brief + structured recommendation cards.
   ============================================================ */

export function parseSummary(raw) {
  const out = { executive: "", recommendations: [] };
  if (!raw) return out;

  const sections = [];
  let current = { heading: "", lines: [] };
  for (const line of raw.split("\n")) {
    const h = line.match(/^#{2,4}\s+(.*)/);
    if (h) {
      if (current.lines.length || current.heading) sections.push(current);
      current = { heading: h[1].trim(), lines: [] };
    } else {
      current.lines.push(line);
    }
  }
  sections.push(current);

  const execParts = [];
  for (const sec of sections) {
    const body = sec.lines.join("\n").trim();
    if (/recommend|mitigation|next steps|action/i.test(sec.heading)) {
      out.recommendations.push(...parseRecItems(body));
    } else if (body) {
      execParts.push(body);
    }
  }

  out.executive = execParts.join("\n\n").trim();
  // If no headings were present and numbered items dominate, split those out too.
  if (!out.recommendations.length) {
    const items = parseRecItems(out.executive);
    if (items.length >= 2) {
      out.recommendations = items;
      out.executive = out.executive.split(/\n\s*1[.)]\s/)[0].trim();
    }
  }
  return out;
}

function parseRecItems(text) {
  const items = [];
  const re = /(?:^|\n)\s*\d+[.)]\s+([\s\S]*?)(?=\n\s*\d+[.)]\s|$)/g;
  let m;
  while ((m = re.exec(text)) !== null) {
    const chunk = m[1].trim().replace(/\n+/g, " ");
    const titled = chunk.match(/^\*\*(.+?)\*\*[:\s—-]*\s*([\s\S]*)/);
    if (titled) items.push({ title: titled[1].trim(), body: titled[2].trim() });
    else items.push({ title: "", body: chunk });
  }
  return items;
}

/** Strip markdown bold markers for plain-text contexts. */
export function stripMd(text) {
  return String(text ?? "").replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, "");
}

/* ============================================================
   Follow-up suggestions — contextual next questions.
   ============================================================ */

export function suggestFollowUps(question, hasChart) {
  const q = (question || "").toLowerCase();
  const out = [];
  if (/compare|vs\b|versus/.test(q)) {
    out.push("Break this comparison down by site");
  } else if (/trend|over time|forecast|predict|20\d\d/.test(q)) {
    out.push("Which entries drive this trend?");
  } else if (hasChart) {
    out.push("How has this changed over time?");
  }
  out.push("Which sites carry the highest risk?");
  out.push("Summarize this for an executive briefing");
  return out.slice(0, 3);
}
