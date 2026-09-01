"""
main.py
-------
FastAPI backend for Project Poseidon. Serves the React frontend:
  GET  /api/categories        -> registry of the 10 upload categories
  GET  /api/status            -> per-category ingestion status
  POST /api/upload            -> multipart upload (category, file)
  GET  /api/schema            -> full schema catalog across all ingested tables
  POST /api/chat              -> ask a question, runs the guarded text-to-SQL loop
  GET  /api/audit             -> recent audit log entries
  POST /api/retention/preview -> dry-run retention purge
  POST /api/retention/execute -> real retention purge (audit-logged)
"""

import math
import time
from datetime import datetime, timezone

import requests
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ingestion import (
    CATEGORIES,
    ingest_category_file,
    get_status,
    get_schema_catalog,
    get_globe_data,
    apply_retention_policy,
    read_audit_log,
    log_chat_exchange,
    read_chat_history,
)
from engine import ask_poseidon
from intelligence import build_intelligence, detect_intent
from decision_engine import compute_enterprise_analytics
from prediction_engine import ask_prediction_engine, wants_prediction

# Hydro Intelligence layer
from weather_service import fetch_nasa_power, fetch_open_meteo
from analytics_service import (
    compute_basin_metrics,
    flood_risk,
    drought_risk,
    basin_health,
    build_insights,
)
from providers import get_providers, set_provider

OLLAMA_URL = "http://127.0.0.1:11434"
CHAT_MODEL = "qwen2.5-coder:7b"

app = FastAPI(title="Project Poseidon API")


def _json_safe(obj):
    """Recursively replace NaN/Infinity floats with None.

    Starlette's JSONResponse encodes with allow_nan=False (strict RFC 8259
    JSON), so a NaN slipping through pandas aggregation (e.g. AVG() over an
    empty/all-null group) raises an unhandled ValueError deep inside response
    rendering -- past every try/except in the route -- and drops that one
    request with a raw 500. Sanitizing before return avoids the crash.
    """
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj

# Vite bumps to 5174/5175/... whenever a prior dev server is still holding
# 5173, so pin to localhost/127.0.0.1 on any port rather than one fixed port.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/categories")
def list_categories():
    return {key: meta["label"] for key, meta in CATEGORIES.items()}


@app.get("/api/status")
def status():
    return get_status()


@app.post("/api/upload")
async def upload(category: str = Form(...), file: UploadFile = File(...)):
    if category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Unknown category '{category}'")
    try:
        file_bytes = await file.read()
        result = ingest_category_file(category, file.filename, file_bytes)
        return {"ok": True, "category": category, "written": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e}")


@app.get("/api/schema")
def schema():
    return get_schema_catalog()


@app.get("/api/globe")
def globe():
    return get_globe_data()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


def _prediction_response(question: str):
    """Build the standard chat response by routing to the Prediction Engine.
    Raises on genuine provider failure -- caller decides how to surface it."""
    meta = detect_intent(question)
    grounding = compute_enterprise_analytics(meta.get("countries"))
    result = ask_prediction_engine(question, grounding)
    response = {
        "sql": None,
        "rows": None,
        "columns": None,
        "summary": result["text"],
        "attempts": [],
        "plan": {"intent": "prediction", "widgets": ["summary", "sources", "followups"], "analytics": {}},
        "sources": {
            "internal": [grounding["source"]] if grounding else [],
            "external": [{
                "name": f"Gemini ({result['model']}) - Strategic Reasoning",
                "detail": "Hydrology/water-stewardship domain reasoning; not measured enterprise data.",
                "estimated": True,
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }],
            "confidence": 0.65 if grounding else 0.5,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    }
    log_chat_exchange({
        "question": question, "sql": None, "row_count": 0,
        "summary": result["text"], "intent": "prediction",
        "enterprise_analytics": grounding,
    })
    return _json_safe(response)


# Intents where an empty enterprise-data result means "the dataset doesn't
# classify things this way" rather than "there is truly nothing to say" --
# e.g. "north India vs south India" has no matching rows (no such column),
# but that's exactly when the user wants reasoning, not a flat rejection.
_REASONABLE_ON_EMPTY = {"comparison", "ranking", "portfolio", "trend", "investment"}


@app.post("/api/chat")
def chat(req: ChatRequest):
    question = req.messages[-1].content if req.messages else ""

    # Query Router: hypothetical / "what if" / strategic questions cannot be
    # answered by querying the enterprise dataset -- routing them into
    # text-to-SQL just produces confidently wrong SQL. Send those straight to
    # the Prediction Engine instead, grounded with any real numbers the
    # Analytics Engine can supply for the countries mentioned.
    if wants_prediction(question):
        try:
            return _prediction_response(question)
        except Exception as e:
            detail = str(e)
            if "GEMINI_API_KEY" in detail:
                detail = "The Prediction Engine isn't configured (missing Gemini API key)."
            return {
                "sql": None, "rows": None, "columns": None,
                "summary": f"The Prediction Engine hit a problem: {detail}",
                "attempts": [],
            }

    catalog = get_schema_catalog()
    if not catalog:
        return {
            "sql": None,
            "rows": None,
            "summary": "No data has been ingested yet. Upload files on the Data Sources page first.",
            "attempts": [],
        }

    # Pass the full message history so the LLM remembers previous context.
    # Never let an exception escape: an unhandled 500 bypasses the CORS
    # middleware and surfaces in the browser as an opaque "Failed to fetch".
    try:
        final_sql, result_df, summary, attempt_log = ask_poseidon(req.messages, catalog)
    except Exception as e:
        detail = str(e)
        if "not found" in detail and "model" in detail.lower():
            detail = (
                "The local model isn't available in Ollama. "
                "Run: ollama pull qwen2.5-coder:7b"
            )
        elif "WinError 10061" in detail or "Connection refused" in detail.lower() or "ConnectError" in type(e).__name__:
            detail = "Ollama isn't running. Start Ollama and try again."
        return {
            "sql": None,
            "rows": None,
            "columns": None,
            "summary": f"The engine hit a problem: {detail}",
            "attempts": [],
        }
    rows = None if result_df is None else result_df.to_dict(orient="records")
    columns = None if result_df is None else list(result_df.columns)

    # The enterprise dataset came back empty for a question that implies a
    # classification it doesn't have (e.g. "north India vs south India" --
    # no such column exists). Per the redesign: don't reject, reason instead.
    if not rows:
        intent_guess = detect_intent(question)["intent"]
        if intent_guess in _REASONABLE_ON_EMPTY:
            try:
                return _prediction_response(question)
            except Exception:
                pass  # fall through to the normal (honest "no data") answer below

    # Dashboard Planner + external enrichment — never allowed to break the answer
    plan, sources = None, None
    try:
        intel = build_intelligence(question, final_sql, columns, rows)
        plan, sources = intel["plan"], intel["sources"]
    except Exception:
        pass

    # Decision Intelligence, phase 1: a pure-pandas Analytics Engine runs
    # alongside the LLM's text-to-SQL answer and contributes structured,
    # source-traceable business metrics (never prose) that the dashboard
    # can render even if the LLM's own numbers are noisy or partial.
    enterprise_analytics = None
    try:
        meta = detect_intent(question)
        enterprise_analytics = compute_enterprise_analytics(meta.get("countries"))
        if enterprise_analytics and plan is not None:
            plan.setdefault("analytics", {})["enterprise"] = enterprise_analytics
    except Exception:
        pass

    response = _json_safe({
        "sql": final_sql,
        "rows": rows,
        "columns": columns,
        "summary": summary,
        "attempts": attempt_log,
        "plan": plan,
        "sources": sources,
    })

    # Persist every exchange as future Prediction Engine training data.
    log_chat_exchange({
        "question": question,
        "sql": final_sql,
        "row_count": len(rows) if rows else 0,
        "summary": summary,
        "intent": (plan or {}).get("intent"),
        "enterprise_analytics": enterprise_analytics,
    })

    return response


@app.get("/api/audit")
def audit(limit: int = 100):
    return read_audit_log(limit)


class RetentionRequest(BaseModel):
    days: int


@app.post("/api/retention/preview")
def retention_preview(req: RetentionRequest):
    return apply_retention_policy(req.days, dry_run=True)


@app.post("/api/retention/execute")
def retention_execute(req: RetentionRequest):
    return apply_retention_policy(req.days, dry_run=False)


# ------------------------------------------------------------------
# Hydro Intelligence — basin analytics + provider management
# ------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _last_n(series_list, n=30):
    """Tail of a POWER [{date, value}] list, safe on None/empty."""
    return (series_list or [])[-n:]


def _om_to_power_like(om: dict) -> dict:
    """Build a minimal POWER-style series dict from Open-Meteo (fallback only)."""
    daily = om.get("daily") or []
    rain = [{"date": d["date"], "value": d.get("precipitation", 0.0)} for d in daily]
    temp = []
    cur = (om.get("current") or {}).get("temperature")
    if cur is not None and daily:
        temp = [{"date": daily[-1]["date"], "value": float(cur)}]
    return {"PRECTOTCORR": rain, "T2M": temp, "RH2M": [], "GWETROOT": [], "EVPTRNS": []}


@app.get("/api/basin")
def basin(name: str = "", lat: float = 0.0, lng: float = 0.0, days: int = 30):
    """Assemble a full basin intelligence report from the live providers.

    Primary source is NASA POWER; if it fails we fall back to Open-Meteo with
    reduced-confidence insights. The whole route is wrapped so a single
    provider failure never returns a 500 — only a total outage yields 503.
    """
    days = max(7, min(days, 365))
    try:
        external = []
        power = None
        try:
            # fetch at least 40 days so anomaly/trend windows stay stable,
            # even when the requested display range is shorter
            power = fetch_nasa_power(lat, lng, days=max(40, days))
        except Exception:
            power = None

        used_power = power is not None
        om = None

        if used_power:
            confidence = 0.85
            n_days = len(power.get("PRECTOTCORR") or [])
            external.append({
                "name": "NASA POWER — Daily Agroclimatology",
                "detail": f"Rainfall, soil wetness, temperature & ET for {lat}, {lng} "
                          f"(MERRA-2 / GPM / GLDAS, {n_days} days)",
                "estimated": False,
                "fetched_at": _now_iso(),
            })
            series_source = power
        else:
            # Fallback: Open-Meteo only.
            try:
                om = fetch_open_meteo(lat, lng)
            except Exception:
                om = None
            if om is None:
                raise HTTPException(
                    status_code=503,
                    detail="No weather providers available for this location right now.",
                )
            confidence = 0.5
            external.append({
                "name": "Open-Meteo — Live Conditions",
                "detail": f"{om['current'].get('temperature')}°C now · {om.get('rain_7d')} mm "
                          f"rain expected over 7 days (point forecast, POWER unavailable)",
                "estimated": True,
                "fetched_at": _now_iso(),
            })
            series_source = _om_to_power_like(om)

        # Analytics (pure computation, never network).
        metrics = compute_basin_metrics(series_source)
        flood = flood_risk(metrics)
        drought = drought_risk(metrics)
        health = basin_health(metrics, flood, drought)
        insights = build_insights(metrics, flood, drought)

        # If we are on the fallback path, temper insight confidence.
        if not used_power:
            for ins in insights:
                ins["confidence"] = round(max(0.6, ins["confidence"] * 0.8), 2)

        series = {
            "rainfall": _last_n(series_source.get("PRECTOTCORR"), days),
            "soil": _last_n(series_source.get("GWETROOT"), days),
            "temperature": _last_n(series_source.get("T2M"), days),
        }

        return _json_safe({
            "location": {"name": name or "Basin", "lat": lat, "lng": lng},
            "metrics": metrics,
            "series": series,
            "health": health,
            "flood": flood,
            "drought": drought,
            "insights": insights,
            "sources": {
                "internal": [],
                "external": external,
                "confidence": confidence,
                "generated_at": _now_iso(),
            },
        })
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Basin intelligence unavailable: {e}")


@app.get("/api/providers")
def providers():
    return get_providers()


class ProviderToggle(BaseModel):
    id: str
    enabled: bool


@app.post("/api/providers")
def providers_set(req: ProviderToggle):
    try:
        return set_provider(req.id, req.enabled)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/health")
def health():
    """Real end-to-end status: backend, and the AI (Ollama) chat engine.

    Never raises -- a broken health check would be worse than no check.
    """
    result = {
        "backend": "online",
        "ai": {
            "provider": "ollama",
            "model": CHAT_MODEL,
            "status": "offline",
            "detail": None,
            "latency_ms": None,
        },
        "generated_at": _now_iso(),
    }
    t0 = time.monotonic()
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        latency_ms = round((time.monotonic() - t0) * 1000)
        names = {m.get("name") for m in r.json().get("models", [])}
        if CHAT_MODEL in names:
            result["ai"].update(status="online", latency_ms=latency_ms)
        else:
            result["ai"].update(
                status="model_missing",
                latency_ms=latency_ms,
                detail=f"Ollama is running but '{CHAT_MODEL}' isn't installed. "
                       f"Run: ollama pull {CHAT_MODEL}",
            )
    except requests.exceptions.ConnectionError:
        result["ai"]["detail"] = "Ollama is not running. Start Ollama and try again."
    except requests.exceptions.Timeout:
        result["ai"].update(status="timeout", detail="Ollama did not respond in time.")
    except Exception as e:
        result["ai"]["detail"] = f"Could not reach Ollama: {e}"

    result["status"] = "healthy" if result["ai"]["status"] == "online" else "degraded"
    return result