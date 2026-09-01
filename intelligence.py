"""
intelligence.py
---------------
The Dashboard Planner + Analytics Engine + External Enrichment layer.

Pipeline per question:
  question -> intent detection -> analytics (pandas computes, never the LLM)
           -> dashboard plan (which widgets, in which order)
           -> external enrichment (only when relevant; never replaces
              enterprise data) -> source transparency block.

The plan contract is deliberately model-agnostic: today intent detection is
fast rule-based logic; an LLM planner can emit the same JSON later without
any frontend change.
"""

import os
import time
from datetime import datetime, timezone

import pandas as pd
import requests

DATA_DIR = "data"

# Server-side centroids for live-weather lookups (subset that matters here).
COUNTRY_LL = {
    "vietnam": (14.1, 108.3), "china": (35.0, 103.8), "indonesia": (-2.5, 118.0),
    "taiwan": (23.7, 121.0), "united states": (39.8, -98.6), "thailand": (15.8, 101.0),
    "sri lanka": (7.9, 80.8), "cambodia": (12.5, 104.9), "south korea": (36.5, 127.9),
    "brazil": (-10.8, -53.1), "italy": (42.8, 12.6), "india": (22.9, 79.6),
    "egypt": (26.6, 29.8), "japan": (36.6, 138.0), "turkey": (39.0, 35.3),
    "bangladesh": (23.7, 90.4), "pakistan": (30.0, 69.0), "mexico": (23.9, -102.5),
    "germany": (51.1, 10.4), "france": (46.6, 2.3), "spain": (40.2, -3.6),
    "portugal": (39.6, -8.0), "morocco": (31.9, -6.9), "philippines": (12.9, 122.9),
    "malaysia": (3.8, 109.7), "myanmar": (21.2, 96.5), "australia": (-25.7, 134.5),
}

_cache: dict = {}  # {key: (expires_epoch, value)}
CACHE_TTL = 6 * 3600


def _cached(key):
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    return None


def _store(key, value):
    _cache[key] = (time.time() + CACHE_TTL, value)
    return value


# ------------------------------------------------------------------
# Site table discovery (the primary enterprise dataset)
# ------------------------------------------------------------------

def _find_site_table():
    """Largest ingested table having a Country column -> (df, path) or None."""
    best = None
    if not os.path.isdir(DATA_DIR):
        return None
    for fname in sorted(os.listdir(DATA_DIR)):
        if not fname.endswith(".csv"):
            continue
        path = os.path.join(DATA_DIR, fname)
        try:
            df = pd.read_csv(path)
        except Exception:
            continue
        country_col = next((c for c in df.columns if c.strip().lower() == "country"), None)
        if country_col and (best is None or len(df) > len(best[0])):
            best = (df, f"{DATA_DIR}/{fname}", country_col)
    return best


def _numeric_risk_columns(df):
    out = []
    for c in df.columns:
        cl = c.lower()
        if any(k in cl for k in ("risk", "stress", "scarcity", "flood", "quality", "overall")):
            if pd.to_numeric(df[c], errors="coerce").notna().mean() > 0.5:
                out.append(c)
    return out


# ------------------------------------------------------------------
# Intent detection (rule-based; same contract an LLM planner could fill)
# ------------------------------------------------------------------

def detect_intent(question: str) -> dict:
    q = f" {question.lower()} "
    countries = [name for name in COUNTRY_LL if f" {name} " in q or f" {name}?" in q
                 or f" {name}," in q or f" {name}." in q]

    wants_live = any(k in q for k in (
        "weather", "rain", "rainfall", "drought", "flood alert", "current conditions",
        "today", "right now", "this week", "forecast",
    ))

    if any(k in q for k in (" vs ", "versus", "compare", "difference between")) or len(countries) >= 2:
        intent = "comparison"
    elif any(k in q for k in ("trend", "over time", "history", "predict", "forecast", "20")):
        intent = "trend"
    elif any(k in q for k in ("invest", "roi", "budget", "fund", "cost")):
        intent = "investment"
    elif any(k in q for k in ("portfolio", "health", "overview", "executive", "summary of", "report")):
        intent = "portfolio"
    elif any(k in q for k in ("highest", "lowest", "top ", "rank", "which country", "which site", "priorit")):
        intent = "ranking"
    else:
        intent = "generic"

    return {"intent": intent, "countries": countries, "wants_live": wants_live}


# ------------------------------------------------------------------
# Analytics (pandas computes; the LLM only explains)
# ------------------------------------------------------------------

def _radar_analytics(df, country_col, countries):
    dims = _numeric_risk_columns(df)[:6]
    if not dims or not countries:
        return None
    series = []
    for name in countries[:3]:
        rows = df[df[country_col].astype(str).str.lower() == name]
        if rows.empty:
            continue
        series.append({
            "name": rows[country_col].iloc[0],
            "values": [round(float(pd.to_numeric(rows[d], errors="coerce").mean()), 2) for d in dims],
        })
    if len(series) < 2:
        return None
    return {"axes": [d.replace("risk", "").strip() for d in dims], "series": series, "max": 5}


def _distribution_analytics(df):
    col = next((c for c in df.columns if "overal" in c.lower() and "risk" in c.lower()), None)
    if col is None:
        cols = _numeric_risk_columns(df)
        col = cols[0] if cols else None
    if col is None:
        return None
    vals = pd.to_numeric(df[col], errors="coerce").dropna().round().astype(int)
    if vals.empty:
        return None
    counts = vals.value_counts().sort_index()
    return {
        "title": f"Site distribution by {col}",
        "data": [{"label": f"Risk {k}", "value": int(v)} for k, v in counts.items()],
    }


def _portfolio_kpis(df, country_col):
    dims = _numeric_risk_columns(df)
    overall = next((c for c in dims if "overal" in c.lower()), dims[0] if dims else None)
    kpis = [
        {"label": "Active Sites", "value": int(len(df))},
        {"label": "Countries", "value": int(df[country_col].nunique())},
    ]
    if overall:
        risks = pd.to_numeric(df[overall], errors="coerce").dropna()
        kpis.append({"label": "Avg Overall Risk", "value": round(float(risks.mean()), 2), "sub": "scale 1–5"})
        kpis.append({"label": "High-Risk Sites", "value": int((risks >= 4).sum()), "sub": "risk ≥ 4"})
    return kpis


# ------------------------------------------------------------------
# External enrichment (never replaces enterprise data; always labeled)
# ------------------------------------------------------------------

def _iso2_map(df, country_col):
    code_col = next((c for c in df.columns if "country code" in c.lower()), None)
    if not code_col:
        return {}
    pairs = df[[country_col, code_col]].dropna().drop_duplicates()
    return {str(r[country_col]).lower(): str(r[code_col]) for _, r in pairs.iterrows()}


def fetch_water_stress(country: str, iso2: str):
    """World Bank ER.H2O.FWST.ZS — freshwater withdrawal as % of available."""
    key = f"wb:{iso2}"
    if (hit := _cached(key)) is not None:
        return hit
    try:
        r = requests.get(
            f"https://api.worldbank.org/v2/country/{iso2}/indicator/ER.H2O.FWST.ZS",
            params={"format": "json", "mrnev": 1}, timeout=20,
        )
        row = r.json()[1][0]
        return _store(key, {
            "name": "World Bank — Water Stress",
            "detail": f"{country}: {round(float(row['value']), 1)}% of available freshwater withdrawn ({row['date']})",
            "estimated": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
    except Exception:
        return None


def fetch_live_weather(country: str):
    """Open-Meteo — current conditions + 7-day rainfall outlook."""
    ll = COUNTRY_LL.get(country.lower())
    if not ll:
        return None
    key = f"om:{country.lower()}"
    if (hit := _cached(key)) is not None:
        return hit
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": ll[0], "longitude": ll[1],
                "current": "temperature_2m,precipitation",
                "daily": "precipitation_sum", "forecast_days": 7, "timezone": "UTC",
            }, timeout=8,
        )
        d = r.json()
        rain7 = round(sum(v or 0 for v in d["daily"]["precipitation_sum"]), 1)
        return _store(key, {
            "name": "Open-Meteo — Live Conditions",
            "detail": f"{country}: {d['current']['temperature_2m']}°C now · {rain7} mm rain expected over 7 days (country centroid)",
            "estimated": True,  # centroid-level, not site-level
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
    except Exception:
        return None


# ------------------------------------------------------------------
# The planner: assemble plan + sources for one answered question
# ------------------------------------------------------------------

WIDGETS_BY_INTENT = {
    "comparison": ["summary", "kpis", "insights", "radar", "chart", "table", "sources", "recommendations", "followups"],
    "ranking":    ["summary", "kpis", "insights", "chart", "distribution", "table", "sources", "recommendations", "followups"],
    "portfolio":  ["summary", "kpis", "distribution", "insights", "table", "sources", "recommendations", "followups"],
    "trend":      ["summary", "kpis", "insights", "chart", "table", "sources", "recommendations", "followups"],
    "investment": ["summary", "kpis", "insights", "chart", "table", "sources", "recommendations", "followups"],
    "generic":    ["summary", "kpis", "insights", "chart", "table", "sources", "recommendations", "followups"],
}


def build_intelligence(question: str, sql: str | None, columns, rows) -> dict:
    """Returns {"plan": {...}, "sources": {...}} — safe to call on any result."""
    meta = detect_intent(question)
    intent, countries, wants_live = meta["intent"], meta["countries"], meta["wants_live"]

    analytics = {}
    internal_sources = []
    external = []

    site = _find_site_table()
    if site:
        df, path, country_col = site

        # countries can also come from the answer itself
        if not countries and columns and rows:
            ccol = next((c for c in columns if "country" in c.lower()), None)
            if ccol:
                countries = [str(r.get(ccol, "")).lower() for r in rows[:3] if r.get(ccol)]

        if intent == "comparison":
            radar = _radar_analytics(df, country_col, countries)
            if radar:
                analytics["radar"] = radar
                internal_sources.append(path)

        if intent in ("ranking", "portfolio"):
            dist = _distribution_analytics(df)
            if dist:
                analytics["distribution"] = dist
                internal_sources.append(path)

        if intent == "portfolio":
            analytics["kpis"] = _portfolio_kpis(df, country_col)

        # enrichment: external context for the countries in play
        iso2 = _iso2_map(df, country_col)
        for name in countries[:2]:
            if intent in ("comparison", "ranking", "portfolio") or wants_live:
                code = iso2.get(name.lower())
                if code:
                    ws = fetch_water_stress(name.title(), code)
                    if ws:
                        external.append(ws)
            if wants_live:
                lw = fetch_live_weather(name.title())
                if lw:
                    external.append(lw)

    # tables actually queried by the SQL
    if sql:
        for fname in (os.listdir(DATA_DIR) if os.path.isdir(DATA_DIR) else []):
            ref = f"{DATA_DIR}/{fname}"
            if fname.endswith(".csv") and ref in sql and ref not in internal_sources:
                internal_sources.append(ref)

    widgets = list(WIDGETS_BY_INTENT.get(intent, WIDGETS_BY_INTENT["generic"]))
    if "radar" in widgets and "radar" not in analytics:
        widgets.remove("radar")
    if "distribution" in widgets and "distribution" not in analytics:
        widgets.remove("distribution")

    confidence = 0.9 if rows else 0.4
    if external:
        confidence = min(confidence, 0.85)  # blended answers carry blended certainty

    return {
        "plan": {"intent": intent, "widgets": widgets, "analytics": analytics},
        "sources": {
            "internal": internal_sources,
            "external": external,
            "confidence": confidence,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    }
