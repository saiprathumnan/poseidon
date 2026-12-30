# Project Poseidon

**An AI copilot for corporate water-risk data: ask questions in plain English, test "what if" scenarios, and check live basin conditions anywhere on Earth.**

Poseidon lets a sustainability team upload their water-risk spreadsheets and query them conversationally. A local LLM turns questions into SQL, a security guard checks every query before it runs, and a 3D globe pulls live rainfall, soil and drought signals from NASA. Uploaded data stays on the machine; the only outside calls are optional (Gemini for strategic reasoning, NASA POWER and Open-Meteo for weather).

![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-query%20engine-FFF000?logo=duckdb&logoColor=black)
![Ollama](https://img.shields.io/badge/Ollama-qwen2.5--coder%3A7b-black)
![Gemini](https://img.shields.io/badge/Gemini-2.5%20Flash-4285F4?logo=google&logoColor=white)
![three.js](https://img.shields.io/badge/three.js-globe-000000?logo=threedotjs)

![Poseidon home](docs/screenshots/home.jpg)

---

## Why it exists

Companies track water risk across dozens of sites in spreadsheets: risk assessments, CDP disclosures, site prioritisation, basin data. Answering a simple question ("which country has our highest flood risk?") usually means someone digging through files by hand. Poseidon makes that a chat question, keeps every number traceable to its source file, and keeps the data private by running the main model locally.

The hard part is safety. Letting an LLM write SQL against files on disk is effectively giving the chat box file read/write access. Poseidon's SQL guard is built to close that hole (see [Security model](#security-model)).

## Features

### Data copilot (text-to-SQL chat)
- Upload CSV or Excel files into 10 water-stewardship categories (WRI integration, risk assessments, site prioritisation, baseline and targets, CDP report, basin pipeline data and more).
- Ask in plain English. A local model (Ollama, `qwen2.5-coder:7b`) writes a DuckDB `SELECT`, `sql_guard.py` validates it, DuckDB runs it, and the model writes a business summary with recommendations.
- Answers that compare or rank countries can add national water-stress figures from the **World Bank** indicator API.
- Up to 3 self-correcting attempts: if a query is rejected or fails, the error goes back to the model to fix.

### Decision intelligence
A router picks the right engine for each question:
- **Analytics engine** (`decision_engine.py`): plain pandas, no LLM. Computes ground-truth portfolio figures such as risk distribution, highest-risk country and trend, each traceable to its source file.
- **Prediction engine** (`prediction_engine.py`): "what if" and strategy questions go to Gemini 2.5 Flash, grounded with the analytics engine's real numbers. Anything that isn't from the data must be labelled as an assumption with a confidence score.
- If the data can't answer a question (for example it asks about regions the dataset doesn't have), Poseidon falls back to reasoning rather than just saying "no data".

### Basin intelligence (3D globe)
- Click anywhere on an interactive globe (`react-globe.gl` + three.js).
- Live rainfall, soil wetness, temperature and evapotranspiration from **NASA POWER**, with **Open-Meteo** as a fallback.
- Flood, drought and overall-health gauges, each with a reason, a confidence score and a source citation.
- 7-day, 30-day, 90-day and 1-year timelines, with CSV/JSON export.

![Chat, globe and basin gauges](docs/screenshots/basin-intelligence.jpg)

### Data governance
- **Audit log:** every upload and purge is recorded (JSONL) and viewable in the app.
- **Retention policy:** preview, then purge non-critical rows older than N days. Critical categories (site prioritisation, baseline and targets, data governance, CDP report) are never purged.
- **Provider console:** turn each external data source on or off, and a health check confirms Ollama is running *and* the right model is installed.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[React frontend<br/>Home: chat, dashboard, globe<br/>Knowledge Hub · Settings]
    end
    subgraph Backend[FastAPI backend]
        Ingest[ingestion.py<br/>CSV/XLSX ingest,<br/>retention, audit]
        Engine[engine.py<br/>text-to-SQL loop,<br/>self-correction]
        Guard[sql_guard.py<br/>AST validation]
        Decision[decision_engine.py<br/>pandas analytics]
        Predict[prediction_engine.py<br/>what-if reasoning]
        Weather[weather_service.py]
        Analytics[analytics_service.py<br/>flood, drought, health risk]
        Providers[providers.py<br/>registry and toggles]
    end
    Files[(data/*.csv<br/>logs/*.jsonl)]
    Duck[(DuckDB)]
    Ollama[Ollama<br/>local LLM]
    Gemini[Gemini 2.5 Flash<br/>optional]
    Climate[NASA POWER /<br/>Open-Meteo]

    UI -- src/api.js --> Backend
    Ingest --> Files
    Engine --> Ollama
    Engine --> Guard --> Duck
    Duck -- reads --> Files
    Decision --> Files
    Predict -- grounded with real numbers --> Decision
    Predict --> Gemini
    Weather -- climate readings --> Analytics
    Weather -- checks enabled --> Providers
    Weather --> Climate
```

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, React Router 6, Vite 5, react-globe.gl, three.js, topojson-client |
| Backend | Python, FastAPI, Uvicorn |
| Data | pandas, openpyxl, DuckDB (queries the CSVs directly) |
| Local LLM | Ollama with `qwen2.5-coder:7b` (SQL generation and summaries) |
| Strategic reasoning | Gemini 2.5 Flash over REST (optional) |
| Query safety | sqlglot AST parsing (DuckDB dialect) |
| External data | NASA POWER, Open-Meteo, World Bank |
| Storage | CSV files in `data/`, JSONL logs in `logs/`, provider config in `config/providers.json` |

## Security model

DuckDB can read and write arbitrary files (`read_csv`, `COPY TO`, `ATTACH`, extensions). Passing an LLM's output straight to DuckDB would turn the chat box into a file read/write tool. `sql_guard.py` parses every query into a syntax tree with sqlglot (not regex) and enforces three rules:

1. **One statement, and it must be a `SELECT`.** No `INSERT`, `UPDATE`, `DELETE`, `COPY`, `ATTACH`, `INSTALL`, `PRAGMA`, `CREATE` or `DROP`.
2. **Every table must be a file that was actually uploaded.** No arbitrary paths.
3. **No dangerous functions anywhere in the query**, including `read_csv`, `read_json`, `read_parquet`, `glob`, `system` and `getenv`.

A rejected query returns a readable error to the model for another attempt. API keys are read from a gitignored `.env` at call time and are never logged or echoed.

## Getting started

### Prerequisites
- Python 3.13+
- Node.js
- [Ollama](https://ollama.com) with the model pulled:

```bash
ollama pull qwen2.5-coder:7b
```

### Configure (optional keys)

```bash
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Turns on the prediction engine for "what if" questions. Without it, those questions get a "not configured" message. |
| `EARTHDATA_TOKEN` | For the NASA GES DISC Data Rods adapter, which currently ships disabled (see limitations). |

### Run

```bash
# Backend (port 8420)
pip install -r requirements.txt
python -m uvicorn main:app --port 8420

# Frontend (port 5173), second terminal
npm install
npm run dev
```

Open http://localhost:5173. On Windows, `start-poseidon.ps1` does all of this: it checks Ollama and the model, makes sure port 8420 belongs to Poseidon, and runs the backend under a self-restarting watchdog.

On a CPU-only machine the 7B model takes about 60–90 seconds for simple questions. Change `MODEL` in `engine.py` to a smaller model for faster answers.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/upload` | Upload a CSV/XLSX into a category |
| `POST` | `/api/chat` | Ask a question (routed to SQL copilot or prediction engine) |
| `GET` | `/api/basin` | Live conditions and risk gauges for a location |
| `GET` | `/api/globe` | Data for the globe view |
| `GET` | `/api/schema` | Columns of every ingested file |
| `GET` | `/api/audit` | Audit log |
| `POST` | `/api/retention/preview` · `/execute` | Dry-run or run the retention purge |
| `GET`/`POST` | `/api/providers` | List or toggle data providers |
| `GET` | `/api/health` | Backend, Ollama and model health |

## Known limitations

- Basin intelligence works at point or country-centroid resolution, not true watershed boundaries.
- The router picks one engine per question; merging analytics and prediction into one answer isn't built yet.
- The NASA GES DISC Data Rods adapter is built and authenticated but disabled, because the upstream endpoint currently returns an HTML page instead of data.
- The Windows watchdog survives backend crashes but not a reboot.
- There are no automated tests yet. Bugs found during live verification, with root causes, are written up in [AUDIT.md](AUDIT.md).

## Roadmap

- [ ] Merge analytics and prediction answers into one reconciled response
- [ ] Watershed-level (basin polygon) resolution for the globe
- [ ] Conversations page (chat history), Analytics page and executive Reports page; the navigation and placeholder pages exist, the features don't yet
- [ ] Automated test suite
- [ ] Re-enable GES DISC Data Rods once the upstream service returns data

## Project structure

```text
main.py                 FastAPI app and routes
engine.py               text-to-SQL loop with self-correction
sql_guard.py            AST-based query validation
ingestion.py            categories, upload, retention, audit and chat logs
decision_engine.py      pandas analytics engine
prediction_engine.py    Gemini-backed prediction engine
intelligence.py         intent detection, World Bank context
weather_service.py      NASA POWER / Open-Meteo client
analytics_service.py    flood, drought and health risk
providers.py            data-provider registry
src/                    React frontend (pages, globe, charts, gauges)
```

## License

No license yet. Add a LICENSE file (for example MIT) before others reuse the code.
