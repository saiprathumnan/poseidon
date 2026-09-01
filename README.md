# Project Poseidon

**An AI-native water stewardship copilot.** Poseidon lets you upload enterprise water-risk datasets and ask questions about them in plain English, reason about strategic "what if" scenarios, and explore live basin conditions anywhere on Earth via an interactive 3D globe. Everything runs locally except two optional external calls (Gemini for strategic reasoning, NASA/Open-Meteo for live weather) — your uploaded data itself never leaves the machine.

![Poseidon home](docs/screenshots/home.jpg)

---

## What it does

### 1. Enterprise data copilot (text-to-SQL chat)
Upload CSV/XLSX files across 10 water-stewardship categories (risk assessments, CDP reports, site prioritization, basin pipeline data, …). Ask a question in plain English; a locally-hosted LLM (Ollama, `qwen2.5-coder:7b`) writes a DuckDB `SELECT`, an AST-based guard (`sql_guard.py`, via `sqlglot`) validates it before it ever runs, and the LLM turns the result into a business summary with ESG recommendations. Up to 3 self-correcting retries on a rejected or failing query.

### 2. Decision Intelligence (Analytics + Prediction engines)
A **Query Router** decides how to answer each question:
- Straightforward questions over the ingested data run through the SQL copilot above, alongside a pure-pandas **Analytics Engine** (`decision_engine.py`) that computes ground-truth portfolio metrics (risk distribution, highest-risk country, trend, …) with no LLM involved — every number traceable to its source file.
- Hypothetical/strategic questions ("what if rainfall drops 20%", "should we expand into X") route to a **Prediction Engine** (`prediction_engine.py`) backed by Gemini 2.5 Flash, grounded with the Analytics Engine's real numbers and required to label everything else as a clearly-confidence-scored assumption.
- If the data-driven path comes back empty for a question that implies a classification the dataset doesn't have (e.g. "north vs south region" with no such column), it falls back to the Prediction Engine to reason about it instead of flatly saying "no data."

### 3. Basin Intelligence (interactive 3D globe)
Click any point on a `react-globe.gl` / three.js globe to pull live conditions from **NASA POWER** (rainfall, soil wetness, temperature, evapotranspiration — MERRA-2/GPM/GLDAS), falling back to **Open-Meteo** with reduced-confidence insights if POWER is unavailable. Flood / drought / overall-health risk gauges each come with an explainable reason, a confidence score, and a source citation. 7D/30D/90D/1Y timeline, CSV/JSON export.

![Chat + globe + basin gauges](docs/screenshots/basin-intelligence.jpg)

### 4. Provider registry & health
A Settings console shows and toggles each external data provider (NASA POWER, Open-Meteo, World Bank water stress, GES DISC Data Rods — currently degraded upstream) and polls a real `/api/health` endpoint that confirms Ollama is up **and** the configured model is actually installed, not just that the process is running.

---

## Architecture

```
┌───────────────────────────────────────────────────────────┐
│                React frontend (Vite, :5173)                │
│  Home (chat+dashboard) · Knowledge Hub · Settings · Globe   │
└───────────────────────────┬──────────────────────────────┘
                             │ src/api.js
                             ▼
┌───────────────────────────────────────────────────────────┐
│              FastAPI backend (main.py, :8420)               │
│                                                             │
│  ingestion.py        engine.py            decision_engine.py│
│  ├ category registry ├ text-to-SQL loop   └ pandas metrics  │
│  ├ csv/xlsx ingest   ├ self-correction    prediction_engine.py│
│  ├ retention policy  └ small-talk escape  └ Gemini 2.5 Flash │
│  └ audit + chat log         │                               │
│                       sql_guard.py                          │
│                       (AST validation)                      │
│                                                             │
│  weather_service.py   analytics_service.py   providers.py   │
│  └ NASA POWER /       └ flood/drought/health  └ registry +  │
│    Open-Meteo           risk computation        toggles     │
└──────┬───────────┬───────────┬──────────┬──────────┬───────┘
       ▼           ▼           ▼          ▼          ▼
   data/*.csv   DuckDB      Ollama      Gemini    NASA POWER /
   logs/*.jsonl (execution) (qwen2.5-  2.5 Flash   Open-Meteo
                             coder:7b)  (strategic
                                        reasoning)
```

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, react-router-dom 6, Vite 5, `react-globe.gl` + three.js, topojson-client |
| Backend | FastAPI + Uvicorn (Python) |
| Data processing | pandas (+ openpyxl for Excel) |
| Query engine | DuckDB (queries CSVs directly) |
| Local LLM | Ollama running `qwen2.5-coder:7b` (text-to-SQL, summaries) |
| Strategic reasoning | Gemini 2.5 Flash, called directly via REST (grounded with real portfolio numbers) |
| SQL validation | sqlglot (DuckDB dialect AST parsing) |
| External data | NASA POWER (agroclimatology), Open-Meteo (fallback), World Bank water stress |
| Storage | Flat CSV files in `data/`, JSONL audit + chat logs in `logs/`, provider config in `config/providers.json` |

## Security model

DuckDB can read and write arbitrary files on disk (`read_csv`, `COPY TO`, `ATTACH`, extensions, …). Handing an LLM's raw output straight to `duckdb.query()` would turn the chat box into an arbitrary file read/write primitive. `sql_guard.py` prevents this via a real sqlglot AST parse (not regex guessing):

1. **Exactly one statement, and it must be a SELECT** — no INSERT/UPDATE/DELETE/COPY/ATTACH/INSTALL/PRAGMA/CREATE/DROP/etc.
2. **Every table reference must exactly match an ingested file** in `data/` — no arbitrary paths.
3. **No dangerous functions** anywhere in the query tree — `read_csv`, `read_json`, `read_parquet`, `glob`, `system`, `getenv`, and friends are all blocked even inside a SELECT.

Violations raise a human-readable error fed back to the LLM for a self-correction retry. Secrets (`GEMINI_API_KEY`, `EARTHDATA_TOKEN`) are parsed manually from a gitignored `.env` at call time — never hardcoded, logged, or echoed.

## Retention & audit

- **Audit log** — every ingest and retention purge is appended to `logs/audit.log` (JSONL), readable via `/api/audit`.
- **Chat log** — every chat exchange (question, SQL, row count, summary, intent, analytics snapshot) is appended to `logs/chat_history.jsonl` for future model training/analysis.
- **Retention policy** — `/api/retention/preview` (dry-run) and `/api/retention/execute` purge non-critical rows older than N days. Critical categories (Site Prioritization, Baseline & Targets, Data Governance, CDP Report) are never purged.

## How to run

**Prerequisites:** Node.js, Python 3.13+, and [Ollama](https://ollama.com) with the model pulled:

```sh
ollama pull qwen2.5-coder:7b
```

**Configure secrets** — copy `.env.example` to `.env` and fill in what you have:

```sh
cp .env.example .env
```

- `GEMINI_API_KEY` — optional, enables the Prediction Engine for strategic/"what if" questions. Without it, those questions return a friendly "not configured" message instead of crashing.
- `EARTHDATA_TOKEN` — optional, for the NASA GES DISC Data Rods adapter (currently ships disabled — the upstream endpoint returns HTML, not data).

**Backend** (port 8420):

```sh
pip install -r requirements.txt
python -m uvicorn main:app --port 8420
```

**Frontend** (port 5173):

```sh
npm install
npm run dev
```

Open http://localhost:5173. On Windows, `start-poseidon.ps1` automates all of the above — it verifies Ollama is running with the right model installed, checks that port 8420 is actually held by Poseidon (not a stray process) before reusing it, and runs the backend inside a self-restarting watchdog.

> **Notes**
> - CORS is regex-matched to any `localhost`/`127.0.0.1` port, so the frontend works regardless of which port Vite lands on.
> - On a CPU-only machine the 7B model answers in roughly 60–90s for simple questions, up to a few minutes for open-ended ones with a Prediction Engine fallback. Swap `MODEL` in `engine.py` for a smaller model for faster responses.

## Known limitations

- Basin intelligence is at country/point resolution (centroid), not true watershed polygons.
- The Decision Intelligence "merge" step (Analytics + Prediction reconciled into a single answer) isn't built yet — today the router picks exactly one engine per question.
- GES DISC Data Rods adapter is built and authenticated but ships disabled — the upstream endpoint currently serves an HTML shell instead of data.
- The watchdog (`start-poseidon.ps1`) survives backend crashes but not a full machine reboot; there's no OS-level auto-start configured yet.

See `AUDIT.md` for the full build/debugging history, including root-cause analyses of every bug found during live verification.
