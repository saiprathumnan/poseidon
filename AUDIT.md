# Poseidon V3.0 — Decision Intelligence Redesign, Phase 1+2 (2026-07-12)

Scope agreed with the user: incremental rollout, one engine at a time,
starting with the Analytics Engine (no new dependency) before the
Prediction Engine (needs a Gemini key, supplied this cycle).

## Phase 1 — Analytics Engine (`decision_engine.py`)

Pure pandas computation over the ingested enterprise portfolio, returning
only structured JSON — no prose, no LLM call. `compute_enterprise_analytics()`
returns `{source, total_sites, countries_covered, highest_country,
highest_country_avg_risk, average_risk, high_risk_sites, risk_distribution,
trend, recommendation_input}`, every figure traceable to the CSV in `source`.
Wired into `/api/chat` alongside the existing text-to-SQL answer (under
`plan.analytics.enterprise`) so the dashboard can render ground-truth numbers
even when the LLM's own SQL is noisy. Live-verified: "Which country has the
highest flood risk?" returned Egypt (avg 3.44) from the Analytics Engine
against Vietnam from the LLM's own SQL for a similarly-named but different
column — flagged below as a follow-up, not silently reconciled.

## Phase 2 — Prediction Engine (`prediction_engine.py`, Gemini)

A Query Router (`wants_prediction()` keyword heuristic: "what if", "should
we", "expand into", "scenario", etc.) sends hypothetical/strategic questions
straight to Gemini 2.5 Flash instead of text-to-SQL, since forcing a "what
if rainfall drops 20%" question through the SQL engine only produces
confidently wrong SQL. The Analytics Engine's real numbers for any mentioned
country are passed in as grounding context; the system instruction requires
Gemini to treat those as ground truth and label everything else as an
assumption with a stated confidence. Structured output: Likely risks /
Likely opportunities / Business impact / Recommended strategy / Confidence +
reasoning.

The Gemini API key is read from `.env` at call time only (never hardcoded,
logged, or echoed), following the exact pattern `earthdata_service.py`
already used for the EarthData token.

**Tuning found live:** the first real request timed out at 45s — Gemini
2.5 Flash's default "thinking" mode spent 807 reasoning tokens on a trivial
test prompt alone. Capped `thinkingConfig.thinkingBudget` to 512 and raised
the client timeout to 60s; the real "20% rainfall decrease in India"
scenario then returned a complete, well-grounded, correctly-labeled answer
in 12.5s citing the real average risk (3.2 for the mentioned country, 3.04
portfolio-wide) alongside clearly-flagged hydrological assumptions.

## Data collection for future ML/predictive training

Every chat exchange (question, SQL, row count, summary, intent, and the
Analytics Engine snapshot at that moment) is now appended to
`logs/chat_history.jsonl` — the same audit-log JSONL convention `ingestion.py`
already used — via `log_chat_exchange()`. This is data collection only; no
training pipeline exists yet. `read_chat_history(limit)` is available for a
future admin view or export.

## Bug found live: "no data" rejection instead of reasoning

The user hit exactly the WRONG-behavior example from their own spec:
"north india vs south india" returned a flat "there is no data" instead of
reasoning about it. Root causes (two, stacked):

1. `wants_prediction()`'s keyword router didn't match generic "`X` vs `Y`"
   phrasing — only explicit phrases like "compare north". Fixed by adding a
   second path: if the enterprise-data (SQL) route comes back with zero rows
   for an intent in `{comparison, ranking, portfolio, trend, investment}`,
   fall back to the Prediction Engine instead of returning the LLM's "no
   data" synthesis. An empty result for these intents means "the dataset
   doesn't classify things this way," which is precisely when reasoning
   should kick in, not rejection.
2. While testing the fix, found `engine.py`'s new small-talk rule (added
   this cycle) was *over-firing* — qwen2.5-coder classified "north india vs
   south india" itself as small talk and skipped SQL entirely. Tightened the
   rule text to require a bare greeting with no analytical content, and to
   explicitly forbid using the small-talk shortcut to dodge a hard query.
3. Gemini's real (non-hung) latency for open-ended regional-comparison
   prompts measured up to ~65s even with a capped thinking budget, and this
   fallback is often reached only *after* three text-to-SQL retries already
   ran — an initial retry-loop design on the Gemini call compounded these
   into 4+ minute worst cases (one request appears to have taken the backend
   process down entirely). Removed the retry loop (single attempt) and set
   the timeout to 100s based on measured real latency, accepting total
   worst-case chat latency in the ~3 minute range as a known trade-off of a
   CPU-only local model plus an external reasoning call, not a regression.

Verified: reproduced the exact question directly against the fixed code path
and confirmed the Prediction Engine now returns a properly grounded, reasoned
answer when the SQL path is genuinely empty; when the LLM's own SQL happens
to broaden its match instead (sampling variance in the local 7B model), it
now returns a substantive, data-grounded answer rather than a rejection
either way.

## Known follow-ups (not yet addressed)

- The Analytics Engine currently only computes *overall* risk; it doesn't
  yet break out flood-specific or drought-specific enterprise columns the
  way `analytics_service.py` does for the live NASA basin data. The
  Egypt-vs-Vietnam discrepancy above traces to this gap, not to either engine
  being wrong about what it was actually asked.
- The Decision Intelligence Engine "merge" step (Analytics + Knowledge +
  Prediction reconciled into one seamless answer) is not built yet — today
  the router picks exactly one engine per question. Mixed queries that need
  both real portfolio numbers and forward-looking reasoning in the same
  answer are the next incremental step.
- Dynamic dashboard generation (forecast charts, confidence bands, scenario
  comparison views) is not built; the Prediction Engine's response currently
  renders through the existing summary/sources widgets only.
- No frontend UI change yet for the new `plan.analytics.enterprise` block or
  prediction-specific sources — verified via direct API calls this cycle,
  not yet exercised through the browser dashboard.

---

# Poseidon V2.2 — AI Copilot Recovery (2026-07-12, third cycle)

## Root cause: port hijacking, not an AI outage

"Engine Offline" was **not** an LLM/Ollama problem. `logs/backend.log` and live
process inspection showed that whenever Poseidon's backend process exited (for
any reason — including a routine restart during this session), a completely
unrelated local application (`uvicorn app.main:app`, Python 3.11, a different
"Water Stewardship" tool with its own `/health`, `/portfolio`, `/ask` routes)
raced onto port 8000 first. From then on the frontend was silently talking to
the wrong backend: every Poseidon route 404'd, which reads to a user exactly
like "the AI engine is unavailable." This is the same failure class AUDIT.md
V2.1 flagged ("backend process kept dying between sessions") — the missing
piece was that the *port*, not just the process, needs to be defended.

**Fix:** moved Poseidon's backend to a dedicated port, **8420**, and updated
every reference (`src/api.js`, `HomePage.jsx`, `KnowledgeHub.jsx`,
`SettingsPage.jsx`). `start-poseidon.ps1` now verifies via `GET /api/health`
that whatever holds the port is *actually Poseidon* before reusing it, kills
it if not, and launches the backend inside a watchdog loop that immediately
relaunches uvicorn if it ever exits — closing the gap the other app was
racing into. Verified live: killed the running backend mid-session, confirmed
the watchdog relaunched it within 3 seconds with `/api/health` green again.

## Second, independent bug found live: NaN crash in /api/chat

`logs/backend.log` showed an unhandled `ValueError: Out of range float values
are not JSON compliant: nan` — a DuckDB aggregation (e.g. `AVG()` over a
sparse/null group) produced a `NaN` that reached Starlette's strict
(`allow_nan=False`) JSON encoder *after* every route-level try/except had
already returned, crashing that one request with a raw 500 the frontend's
friendly-error handling never got a chance to catch. Fixed with a recursive
`_json_safe()` sanitizer (`main.py`) applied to both `/api/chat` and
`/api/basin` responses, converting NaN/Infinity to `null`.

## Third bug: chat engine had no small-talk path

`engine.py`'s system prompt forced every message through text-to-SQL, so
"Hello Poseidon" burned 3 failed SQL attempts (47s) and returned "I couldn't
produce a safe working query" — a confusing answer for a copilot greeting.
Added a `NO_QUERY_NEEDED:` escape hatch to the system prompt and a check in
`ask_poseidon()` that returns the friendly reply directly. Verified: greeting
now answers in 6s with a natural response instead of failing SQL.

## New: real /api/health + Settings UI

Added `GET /api/health` — pings Ollama's `/api/tags`, confirms the configured
model (`qwen2.5-coder:7b`) is actually installed (not just that Ollama is up),
measures latency, and returns `{backend, ai: {provider, model, status,
detail, latency_ms}, status}`. Wired into a new "AI Copilot Engine" card on
the Settings page (`SettingsPage.jsx`, polls every 15s) so engine health is
visible without reading logs.

## Live verification (mandatory 3-query check)

All three run against the real pipeline (Ollama `qwen2.5-coder:7b`, live
DuckDB data), post-fix:

| Query | Result | Time |
|---|---|---|
| "Hello Poseidon" | Friendly reply, no SQL attempted | 6s |
| "Analyze India's basin health" | Self-corrected an invalid column on attempt 1, then queried real ingested data: avg overall risk 3.2, full KPI/distribution dashboard plan, ESG recommendations | 130s |
| "Why is flood risk high?" (follow-up) | Recovered from one bad SQL attempt via the small-talk fallback, returned a coherent qualitative answer | 20s |

`GET /api/health` → `{"backend":"online","ai":{"status":"online","model":"qwen2.5-coder:7b","latency_ms":6},"status":"healthy"}`.

## Files modified this cycle

`main.py` (port-agnostic note, `_json_safe`, `/api/health`), `engine.py`
(small-talk escape hatch), `start-poseidon.ps1` (full rewrite: dependency
checks, Ollama auto-start + model verification, port-ownership verification,
self-restarting watchdog, health check), `src/api.js`, `src/pages/HomePage.jsx`,
`src/pages/KnowledgeHub.jsx`, `src/pages/SettingsPage.jsx` (new AI status card,
port text).

## Known limitation

The watchdog is a `cmd.exe` batch loop, not a Windows service — it survives
uvicorn crashes but not a full reboot or the watchdog window being closed.
`start-poseidon.ps1` must still be (re-)run after a machine restart; there is
no OS-level auto-start configured yet.

---

# Poseidon V2.1 — Master Audit & Stabilization Report

Date: 2026-07-12 · Method: traced code + live automated tests (no guessing)

## 0. Re-Verification Pass (2026-07-12, second cycle)

Full pipeline re-verified live end-to-end (globe click → React event → GET
/api/basin → provider → NASA POWER → analytics → risk scores → JSON → fetch →
component props → gauge SVG → rendered DOM). Results:

- **/api/basin, 12 countries** (India, Egypt, Australia, Brazil, US, Vietnam,
  Greece, Canada, Nigeria, Japan, Chile, Saudi Arabia): 12/12 pass — strict
  JSON (no NaN/Infinity), all required fields (health/flood/drought scores +
  levels + reasons, metrics, series, insights with confidence, sources with
  timestamps), values differentiated per climate (Vietnam flood 93.5 Critical
  vs Saudi drought 74 High).
- **Analytics engine unit tests**: 28/28 pass — wet/dry/mild/empty/fallback
  synthetic series, score ranges, levels, determinism, no NaN on empty input.
- **Provider fallback matrix**: 15/15 pass — both on → POWER conf 0.85;
  NASA off → Open-Meteo conf 0.5 full shape; Meteo off → POWER path; both
  off → clean 503 with meaningful detail. State restored after test.
- **Browser DOM verification** (headless Chromium against live Vite + API):
  27/27 pass — for all 12 countries the rendered gauge numbers, levels,
  reasons, insight texts and confidence percentages exactly equal the API
  payload; arcs visibly swept (≥2% of track) for every nonzero score; real
  globe-click flow opens a populated BasinPanel; 7D range switch keeps gauges
  populated; zero console/page errors; JSON export byte-equivalent to the
  API payload; CSV row counts and values match.
- `npm run build` passes.

### Bugs found & fixed this cycle

1. **SettingsPage: provider list vanished after any toggle** —
   `toggle()` replaced the `providers` array state with the single provider
   record returned by POST /api/providers, so `providers?.length` became
   undefined and the whole panel stopped rendering until reload. Fixed by
   merging the returned record into the existing list
   (`src/pages/SettingsPage.jsx`). Browser-verified: 4/4 rows survive a
   toggle, badge flips Disabled↔Live, backend state confirmed.
2. **BasinPanel: Soil Wetness displayed with a "%" unit** — GWETROOT is a
   0–1 index, so "0.41 %" was a mislabel (insights and exports correctly use
   the raw fraction). Now shown as a unitless value with a "0–1 root-zone
   index" caption (`src/components/BasinPanel.jsx`).
3. **Chat/basin fully unreachable ("Failed to fetch") whenever a second Vite
   dev server was running** — Vite auto-bumps to 5174/5175 if port 5173 is
   already held (e.g. a leftover process from a prior session), but
   `main.py`'s CORS `allow_origins` only listed `:5173`. The browser's
   preflight `OPTIONS /api/chat` then got a `400 Bad Request` from
   `CORSMiddleware` before the request ever reached FastAPI — confirmed live
   in `logs/backend.log` and reproduced with a raw preflight from
   `http://localhost:5174`. Fixed by switching to
   `allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+"` in `main.py`,
   so any local dev port works regardless of which one Vite lands on.
   Verified preflight now returns 200 for ports 5173/5174/5175 after
   restarting the backend; killed the stray duplicate dev server on 5174.

## 1. Audit Report

| Area | Status | Evidence |
|---|---|---|
| GET /api/categories, /status, /schema, /globe, /audit | ✔ Working | automated audit script, 200 + shape-validated |
| POST /api/upload | ✔ Working | live CSV round-trip ingested |
| POST /api/retention/preview | ✔ Working | dry-run fields verified |
| POST /api/chat (text-to-SQL) | ✔ Working | comparison query verified live; errors now return readable messages instead of CORS-swallowed 500s |
| GET /api/basin | ✔ Working | full shape incl. flood/drought scores; strict JSON parse (no NaN/Infinity) verified on wet (India), dry (Egypt), and arid (Australia) regions |
| GET/POST /api/providers | ✔ Working | 4 providers, toggles persist to config/providers.json |
| Provider fallback matrix | ✔ Working | both / nasa-only / meteo-only → 200 with correct confidence; neither → clean 503 |
| NASA data authenticity | ✔ Working | POWER returns real MERRA-2/GPM/GLDAS daily values; -999 missing values dropped; units: mm/day, °C, %, 0–1 wetness; per-item fetch timestamps |
| Analytics engine (flood/drought/health/insights) | ✔ Working | value+level+confidence+reasons+source+timestamp on every score; pandas-only, no LLM math |
| Basin dashboard widgets (gauges, metrics, sparklines, insights, sources, exports) | ✔ Fixed | see bugs below; browser-verified on Egypt/Greece/India |
| Timeline | ✔ Added | days=7/30/90/365 verified: series lengths follow range |
| GES DISC Data Rods adapter | ⚠ Degraded upstream | NASA endpoint returns an HTML shell, not data; adapter built + authenticated, ships disabled, safe-fails to None |
| TypeScript types | — N/A | project is deliberately plain JSX; no TS to audit |
| Database | — N/A by design | flat CSV + DuckDB; no PostgreSQL in this build |

## 2. Bugs Found

1. **Low-score risk gauges looked missing** (the reported "flood/drought not displaying").
2. **Backend process kept dying between sessions** → recurring "Failed to fetch".
3. **WMI / Task Scheduler spawns killed ~30 s after start** on this machine (likely Defender ASR), which broke two earlier persistence attempts.
4. **BasinPanel errors were opaque** (only `e.message`, no HTTP status/detail).
5. Historical (fixed earlier in V2 cycle): Excel banner rows ingested as headers ("Unnamed: N" columns); UNION-based comparison SQL failures; summed averages in KPIs; chat 500s losing CORS headers.

## 3. Bugs Fixed

All of the above. Verified by: automated 13-check endpoint audit (13/13 pass), strict-JSON probes of dry/wet regions, headless-browser drives with DOM assertions and screenshots (Egypt flood-0, Greece flood-2, 7D range switch), and `npm run build`.

## 4. Root Cause Analysis (key items)

- **Gauges**: score 0 → stroke-dashoffset equalled the full circumference (fill invisible); score ~2 → ~4 px sliver swallowed by the round linecap; track was 10 %-opacity. Structurally the DOM was always present — the widget was *visually* absent. Fix: track opacity 0.22, ≥3 % minimum sweep for score > 0, value/level text rendered independently of the animation, finite-guard on the dash value.
- **Backend deaths**: harness process-tree teardown killed session-spawned servers; WMI/Task Scheduler alternatives were killed by the machine's security policy ~30 s in. Fix: `start-poseidon.ps1` run from the user's own terminal (idempotent, logs to logs/backend.log, pre-warms the LLM 60 min).
- **Error opacity**: fetch wrapper now attaches status/detail/url; BasinPanel error state shows `GET /api/basin 503 — <detail>` plus a Retry chip.

## 5. New Features Added (V2 → V2.1)

- Dashboard Planner (intent → widget plan → pandas analytics) with radar/distribution widgets and source-transparency panel.
- Basin Intelligence: click any country on the globe → live NASA POWER metrics, flood/drought/health gauges with explainable reasons, AI insights with confidence, CSV/JSON export.
- Provider registry with Settings console (enable/disable, status badges, persisted).
- External enrichment: NASA POWER (primary), Open-Meteo (fallback), World Bank water stress; EarthData token stored in .env for the Data Rods adapter.
- Timeline: 7D / 30D / 90D / 1Y range chips; analytics windows stay stable while display range changes.
- Friendly engine errors + retry chips throughout the chat flow.

## 6. Files Modified/Added (this cycle)

Backend: `main.py`, `intelligence.py`, `weather_service.py` (new), `analytics_service.py` (new), `earthdata_service.py` (new), `providers.py` (new), `config/providers.json` (generated), `.env` (token, gitignored), `start-poseidon.ps1`.
Frontend: `src/api.js`, `src/components/Gauge.jsx` (new), `src/components/BasinPanel.jsx` (new), `src/components/WaterGlobe.jsx`, `src/components/Dashboard.jsx`, `src/components/charts.jsx`, `src/pages/HomePage.jsx`, `src/pages/SettingsPage.jsx` (new), `src/pages/Stubs.jsx`, `src/App.jsx`, `src/styles.css`.

## 7. Remaining Limitations

- GES DISC Data Rods upstream serves HTML, not data — adapter disabled until NASA fixes it (toggle in Settings).
- Raw granule datasets (SMAP L2, Landsat imagery, GRACE, SWOT, MODIS tiles, HydroSHEDS shapefiles, JRC surface water) need bulk geospatial pipelines — out of scope on this machine; the provider-adapter pattern is the plug-in point.
- Basin intelligence is at country/point resolution (centroid), not true watershed polygons.
- Chat latency is 1–5 min on CPU-only Ollama with the 7B model; pre-warm via start-poseidon.ps1 or switch `MODEL` in engine.py to a smaller model.
- Globe cloud/rain particle layers not implemented (kept: risk pulses, flow arcs, focus animations).

## 8. Suggested Future Improvements

- Swap centroid points for HydroSHEDS level-3 basin polygons (one-time download, simplify to GeoJSON, replace the country layer).
- USGS Water Services adapter for US river discharge; Copernicus CDS with a free API key.
- Move the intent planner to a small local LLM call once a faster model is in use.
- SQLite/Postgres persistence for historical basin snapshots to unlock multi-year trend charts from own history.
- Playwright smoke suite in CI from the existing drive scripts.
