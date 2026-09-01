"""
weather_service.py
------------------
Reliable weather / agroclimatology providers for the Hydro Intelligence layer.

  fetch_nasa_power  -> NASA POWER daily point data (VERIFIED WORKING primary
                       source): rainfall, temperature, humidity, root-zone soil
                       wetness, evapotranspiration.
  fetch_open_meteo  -> Open-Meteo current conditions + 7-day precipitation
                       forecast (fallback source).

Every fetch: consults providers.is_enabled() first, retries once on failure,
caches results for 30 minutes (same _cache pattern as intelligence.py), and
returns None on final failure — it never raises.
"""

import time
from datetime import datetime, timedelta, timezone

import requests

from providers import is_enabled

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# POWER parameters and what they mean (kept here for downstream labeling).
POWER_PARAMS = ["PRECTOTCORR", "T2M", "RH2M", "GWETROOT", "EVPTRNS"]
POWER_FILL = -999  # POWER's missing-value sentinel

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


def _get_json(url, params, timeout):
    """GET with one retry. Returns parsed JSON or None (never raises)."""
    for attempt in range(2):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
                continue
            return None
    return None


def fetch_nasa_power(lat: float, lng: float, days: int = 40):
    """NASA POWER daily point data for the last `days` days.

    Returns {param: [{"date": "YYYY-MM-DD", "value": float}]} for each of
    PRECTOTCORR, T2M, RH2M, GWETROOT, EVPTRNS (missing -999 values dropped),
    or None if the provider is disabled or the fetch ultimately fails.

    End date is today minus 3 days to respect POWER's data latency.
    """
    if not is_enabled("nasa_power"):
        return None

    end_dt = datetime.now(timezone.utc).date() - timedelta(days=3)
    start_dt = end_dt - timedelta(days=days)
    key = f"power:{round(lat, 3)}:{round(lng, 3)}:{start_dt}:{end_dt}"
    if (hit := _cached(key)) is not None:
        return hit

    params = {
        "parameters": ",".join(POWER_PARAMS),
        "community": "ag",
        "latitude": lat,
        "longitude": lng,
        "start": start_dt.strftime("%Y%m%d"),
        "end": end_dt.strftime("%Y%m%d"),
        "format": "JSON",
    }
    data = _get_json(POWER_URL, params, timeout=30)
    if not data:
        return None

    try:
        parameter = data["properties"]["parameter"]
    except (KeyError, TypeError):
        return None

    out: dict[str, list] = {}
    for param in POWER_PARAMS:
        series = parameter.get(param, {})
        rows = []
        for ymd, value in sorted(series.items()):
            try:
                v = float(value)
            except (TypeError, ValueError):
                continue
            if v == POWER_FILL:  # missing
                continue
            # ymd is "YYYYMMDD"
            iso = f"{ymd[0:4]}-{ymd[4:6]}-{ymd[6:8]}"
            rows.append({"date": iso, "value": v})
        out[param] = rows

    # If POWER returned the structure but every series is empty, treat as failure.
    if not any(out.values()):
        return None

    return _store(key, out)


def fetch_open_meteo(lat: float, lng: float):
    """Open-Meteo current conditions + 7-day daily precipitation.

    Returns {"current": {"temperature": float, "precipitation": float},
             "daily": [{"date": "YYYY-MM-DD", "precipitation": float}],
             "rain_7d": float} or None. Mirrors the working call in
    intelligence.fetch_live_weather.
    """
    if not is_enabled("open_meteo"):
        return None

    key = f"om:{round(lat, 3)}:{round(lng, 3)}"
    if (hit := _cached(key)) is not None:
        return hit

    params = {
        "latitude": lat,
        "longitude": lng,
        "current": "temperature_2m,precipitation",
        "daily": "precipitation_sum",
        "forecast_days": 7,
        "timezone": "UTC",
    }
    data = _get_json(OPEN_METEO_URL, params, timeout=8)
    if not data:
        return None

    try:
        current = data["current"]
        daily_dates = data["daily"]["time"]
        daily_precip = data["daily"]["precipitation_sum"]
    except (KeyError, TypeError):
        return None

    daily = [
        {"date": d, "precipitation": float(p or 0)}
        for d, p in zip(daily_dates, daily_precip)
    ]
    rain_7d = round(sum(row["precipitation"] for row in daily), 1)

    result = {
        "current": {
            "temperature": current.get("temperature_2m"),
            "precipitation": current.get("precipitation"),
        },
        "daily": daily,
        "rain_7d": rain_7d,
    }
    return _store(key, result)
