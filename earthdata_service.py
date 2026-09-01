"""
earthdata_service.py
--------------------
NASA EarthData (GES DISC Data Rods) access for GLDAS point time-series.

The EarthData bearer token is read from e:\\Poseidon\\.env at call time by
parsing the "EARTHDATA_TOKEN=..." line manually — the value is never
hardcoded, logged, or included in any returned payload.

IMPORTANT — VERIFIED BEHAVIOR: the GES DISC Data Rods timeseries.cgi endpoint
currently returns an HTML page (~2.8 KB, containing "<html"), not ASCII data.
`fetch_gldas_timeseries` detects HTML or any parse failure and returns None
(graceful fallback — it never raises). If the endpoint ever returns proper
ASCII data (lines of "timestamp value"), it is parsed into
[{"date": ..., "value": ...}].
"""

import os
import time

import requests

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
DATA_RODS_URL = "https://hydro1.gesdisc.eosdis.nasa.gov/daac-bin/access/timeseries.cgi"

_cache: dict = {}  # {key: (expires_epoch, value)}
CACHE_TTL = 30 * 60  # 30 minutes


def _cached(key):
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    return None


def _store(key, value):
    _cache[key] = (time.time() + CACHE_TTL, value)
    return value


def _read_token() -> str | None:
    """Parse EARTHDATA_TOKEN from .env manually. Never logs the value."""
    try:
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("EARTHDATA_TOKEN="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return value or None
    except Exception:
        return None
    return None


def _parse_ascii(text: str) -> list[dict] | None:
    """Parse Data Rods ASCII ('timestamp value' lines) into [{date, value}].

    Returns None if the payload is HTML or nothing parseable is found.
    """
    if not text or "<html" in text.lower() or "<!doctype" in text.lower():
        return None
    out = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "Date", "Time", "//")):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            value = float(parts[-1])
        except ValueError:
            continue
        date = parts[0]
        out.append({"date": date, "value": value})
    return out or None


def fetch_gldas_timeseries(variable: str, lat: float, lng: float, start: str, end: str):
    """GLDAS point time-series via GES DISC Data Rods.

    variable : Data Rods variable id (e.g. "GLDAS2:GLDAS_NOAH025_3H_v2.1:Rainf_tavg")
    lat, lng : point coordinates
    start,end: "YYYY-MM-DD"

    Returns [{"date", "value"}] on success, or None on any failure (HTML page,
    network error, empty/garbled body). Never raises.
    """
    key = f"gldas:{variable}:{lat}:{lng}:{start}:{end}"
    if (hit := _cached(key)) is not None:
        return hit

    token = _read_token()
    if not token:
        return None

    params = {
        "variable": variable,
        "type": "asc2",
        "location": f"GEOM:POINT({lng}, {lat})",
        "startDate": start,
        "endDate": end,
    }
    headers = {"Authorization": f"Bearer {token}"}

    try:
        r = requests.get(DATA_RODS_URL, params=params, headers=headers, timeout=30)
        parsed = _parse_ascii(r.text)
    except Exception:
        return None

    if parsed is None:
        # Degraded upstream (HTML page) — cache the miss briefly to avoid
        # hammering the endpoint, but return None as the graceful fallback.
        return _store(key, None)

    return _store(key, parsed)
