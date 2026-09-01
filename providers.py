"""
providers.py
------------
Provider registry for the Hydro Intelligence layer. Each external data source
(NASA POWER, GES DISC Data Rods, Open-Meteo, World Bank) is described by a
default record; an operator can enable/disable a provider and the override is
persisted to config/providers.json.

Services must consult `is_enabled(id)` before making any network call so a
disabled or degraded provider is never hit. `get_providers()` merges the
built-in defaults with persisted overrides and annotates each with a live
status: "ok", "degraded", or "disabled".
"""

import os
import json

CONFIG_DIR = "config"
PROVIDERS_FILE = os.path.join(CONFIG_DIR, "providers.json")

# Built-in defaults. `enabled` here is the shipped default; operators may
# override it via set_provider(). `degraded` marks a provider whose upstream
# is known to be unreliable right now (surfaced as status even when enabled).
PROVIDERS = [
    {
        "id": "nasa_power",
        "name": "NASA POWER",
        "description": "Daily agroclimatology (rainfall, temperature, humidity, "
                       "root-zone soil wetness, evapotranspiration) from MERRA-2 / "
                       "GPM / GLDAS. Primary basin data source.",
        "requires_token": False,
        "enabled": True,
        "degraded": False,
    },
    {
        "id": "gesdisc_datarods",
        "name": "GES DISC Data Rods (GLDAS)",
        "description": "NASA EarthData GLDAS point time-series via the Data Rods "
                       "service. Currently degraded — the endpoint returns an HTML "
                       "page instead of ASCII data, so it is disabled by default.",
        "requires_token": True,
        "enabled": False,
        "degraded": True,
    },
    {
        "id": "open_meteo",
        "name": "Open-Meteo",
        "description": "Live current conditions and 7-day precipitation forecast. "
                       "Fallback source when NASA POWER is unavailable.",
        "requires_token": False,
        "enabled": True,
        "degraded": False,
    },
    {
        "id": "world_bank",
        "name": "World Bank",
        "description": "Country-level freshwater withdrawal as a percent of "
                       "available resources (water stress indicator).",
        "requires_token": False,
        "enabled": True,
        "degraded": False,
    },
]

_DEFAULTS_BY_ID = {p["id"]: p for p in PROVIDERS}


def _load_overrides() -> dict:
    """Return {id: {"enabled": bool}} persisted overrides, or {} if none."""
    if not os.path.exists(PROVIDERS_FILE):
        return {}
    try:
        with open(PROVIDERS_FILE) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_overrides(overrides: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(PROVIDERS_FILE, "w") as f:
        json.dump(overrides, f, indent=2)


def _status_for(enabled: bool, degraded: bool) -> str:
    if not enabled:
        return "disabled"
    return "degraded" if degraded else "ok"


def get_providers() -> list[dict]:
    """Merge defaults + persisted overrides, adding a live `status` field."""
    overrides = _load_overrides()
    out = []
    for base in PROVIDERS:
        merged = dict(base)
        ov = overrides.get(base["id"])
        if isinstance(ov, dict) and "enabled" in ov:
            merged["enabled"] = bool(ov["enabled"])
        merged["status"] = _status_for(merged["enabled"], merged.get("degraded", False))
        out.append(merged)
    return out


def is_enabled(provider_id: str) -> bool:
    """True only if the provider exists and is currently enabled."""
    overrides = _load_overrides()
    base = _DEFAULTS_BY_ID.get(provider_id)
    if base is None:
        return False
    ov = overrides.get(provider_id)
    if isinstance(ov, dict) and "enabled" in ov:
        return bool(ov["enabled"])
    return bool(base["enabled"])


def set_provider(provider_id: str, enabled: bool) -> dict:
    """Persist an enabled-state override for one provider. Returns its record."""
    if provider_id not in _DEFAULTS_BY_ID:
        raise ValueError(f"Unknown provider '{provider_id}'")
    overrides = _load_overrides()
    entry = overrides.get(provider_id)
    if not isinstance(entry, dict):
        entry = {}
    entry["enabled"] = bool(enabled)
    overrides[provider_id] = entry
    _save_overrides(overrides)

    base = _DEFAULTS_BY_ID[provider_id]
    merged = dict(base)
    merged["enabled"] = bool(enabled)
    merged["status"] = _status_for(merged["enabled"], merged.get("degraded", False))
    return merged
