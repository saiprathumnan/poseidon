"""
analytics_service.py
--------------------
Pure pandas / python computation over NASA POWER series. No LLM calls, no
network — just deterministic hydrology math that the rest of the stack (and,
later, an LLM narrator) can explain.

  compute_basin_metrics(power_series) -> rainfall / soil / temperature metrics
  flood_risk(metrics)                 -> 0-100 score, level, reasons
  drought_risk(metrics)               -> 0-100 score, level, reasons
  basin_health(metrics, flood, drought) -> 0-100 composite score + color
  build_insights(metrics, flood, drought) -> [{text, confidence}] sentences

`power_series` is the dict returned by weather_service.fetch_nasa_power:
{param: [{"date": "YYYY-MM-DD", "value": float}]}.
"""

import pandas as pd


def _series(power_series: dict, param: str) -> pd.Series:
    """Return a date-sorted float Series for one POWER parameter (may be empty)."""
    rows = (power_series or {}).get(param) or []
    if not rows:
        return pd.Series(dtype="float64")
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"]).sort_values("date")
    return pd.Series(df["value"].astype(float).values, index=df["date"].values)


def _round(x, n=2):
    return None if x is None else round(float(x), n)


def compute_basin_metrics(power_series: dict) -> dict:
    """Derive rainfall, soil-moisture and temperature metrics from POWER data."""
    rain = _series(power_series, "PRECTOTCORR")
    soil = _series(power_series, "GWETROOT")
    temp = _series(power_series, "T2M")
    humidity = _series(power_series, "RH2M")
    et = _series(power_series, "EVPTRNS")

    n_days = int(len(rain))

    # --- rainfall ---------------------------------------------------------
    rain_7d = float(rain.tail(7).sum()) if len(rain) else 0.0
    rain_prev7d = float(rain.iloc[-14:-7].sum()) if len(rain) >= 14 else 0.0
    rain_30d = float(rain.tail(30).sum()) if len(rain) else 0.0
    if rain_prev7d > 0:
        rain_change_pct = (rain_7d - rain_prev7d) / rain_prev7d * 100.0
    elif rain_7d > 0:
        rain_change_pct = 100.0  # rain appeared where there was none
    else:
        rain_change_pct = 0.0

    # consecutive most-recent days with < 1 mm rain
    dry_day_streak = 0
    for v in reversed(rain.tolist()):
        if v < 1.0:
            dry_day_streak += 1
        else:
            break

    # --- soil moisture ----------------------------------------------------
    soil_latest = float(soil.iloc[-1]) if len(soil) else None
    if len(soil) >= 4:
        recent = float(soil.tail(min(7, len(soil))).mean())
        prior = float(soil.iloc[-14:-7].mean()) if len(soil) >= 14 else float(soil.head(max(1, len(soil) - 7)).mean())
        delta = recent - prior
        if delta > 0.02:
            soil_trend = "rising"
        elif delta < -0.02:
            soil_trend = "falling"
        else:
            soil_trend = "stable"
    else:
        soil_trend = "unknown"

    # --- temperature ------------------------------------------------------
    temp_latest = float(temp.iloc[-1]) if len(temp) else None
    temp_mean = float(temp.mean()) if len(temp) else None
    temp_anomaly = (temp_latest - temp_mean) if (temp_latest is not None and temp_mean is not None) else None

    humidity_latest = float(humidity.iloc[-1]) if len(humidity) else None
    et_latest = float(et.iloc[-1]) if len(et) else None

    return {
        "days_observed": n_days,
        "rain_7d": _round(rain_7d, 1),
        "rain_prev7d": _round(rain_prev7d, 1),
        "rain_change_pct": _round(rain_change_pct, 1),
        "rain_30d": _round(rain_30d, 1),
        "dry_day_streak": int(dry_day_streak),
        "soil_wetness": _round(soil_latest, 3),
        "soil_trend": soil_trend,
        "temp_latest": _round(temp_latest, 1),
        "temp_mean": _round(temp_mean, 1),
        "temp_anomaly": _round(temp_anomaly, 1),
        "humidity_latest": _round(humidity_latest, 1),
        "et_latest": _round(et_latest, 2),
    }


def _level(score: float, bands: list[tuple[float, str]]) -> str:
    """bands: list of (min_score, label) sorted high->low."""
    for threshold, label in bands:
        if score >= threshold:
            return label
    return bands[-1][1]


def flood_risk(metrics: dict) -> dict:
    """Flood risk 0-100 from recent rain intensity amplified by soil saturation."""
    rain_7d = metrics.get("rain_7d") or 0.0
    soil = metrics.get("soil_wetness")
    reasons: list[str] = []

    # Rain intensity: ~80 mm/week begins to saturate; scale to ~70 pts.
    rain_score = min(70.0, rain_7d / 80.0 * 70.0)
    if rain_7d >= 40:
        reasons.append(f"Heavy 7-day rainfall of {rain_7d} mm.")
    elif rain_7d >= 15:
        reasons.append(f"Moderate 7-day rainfall of {rain_7d} mm.")
    else:
        reasons.append(f"Low recent rainfall ({rain_7d} mm this week).")

    # Soil saturation amplifies: wet ground sheds water into runoff.
    soil_score = 0.0
    if soil is not None:
        if soil > 0.7:
            soil_score = (soil - 0.7) / 0.3 * 30.0  # up to +30
            reasons.append(f"Ground is saturated (soil wetness {soil}), reducing absorption.")
            rain_score *= 1.25  # amplify runoff when already saturated
        elif soil > 0.5:
            soil_score = (soil - 0.5) / 0.2 * 10.0
            reasons.append(f"Soil moisture is elevated ({soil}).")

    # Rising soil while it rains is an extra warning.
    if metrics.get("soil_trend") == "rising" and rain_7d >= 20:
        reasons.append("Soil moisture is still rising alongside ongoing rain.")

    score = max(0.0, min(100.0, rain_score + soil_score))
    level = _level(score, [(80, "Critical"), (60, "High"), (40, "Moderate"), (20, "Low"), (0, "Very Low")])
    return {"score": round(score, 1), "level": level, "reasons": reasons}


def drought_risk(metrics: dict) -> dict:
    """Drought risk 0-100 from dry streak, low soil, heat anomaly, rain deficit."""
    dry_streak = metrics.get("dry_day_streak") or 0
    soil = metrics.get("soil_wetness")
    temp_anom = metrics.get("temp_anomaly")
    rain_30d = metrics.get("rain_30d")
    reasons: list[str] = []
    score = 0.0

    # Dry-day streak: 14+ consecutive dry days is a strong signal (up to 40).
    streak_score = min(40.0, dry_streak / 14.0 * 40.0)
    score += streak_score
    if dry_streak >= 10:
        reasons.append(f"{dry_streak} consecutive days with negligible rainfall.")
    elif dry_streak >= 4:
        reasons.append(f"{dry_streak}-day dry spell in progress.")

    # Low soil moisture (up to 30).
    if soil is not None:
        if soil < 0.3:
            score += (0.3 - soil) / 0.3 * 30.0
            reasons.append(f"Root-zone soil is dry (wetness {soil}).")
        elif soil < 0.45:
            score += (0.45 - soil) / 0.15 * 12.0
            reasons.append(f"Root-zone soil moisture is below comfortable levels ({soil}).")

    # Positive temperature anomaly drives evaporative demand (up to 15).
    if temp_anom is not None and temp_anom > 0:
        score += min(15.0, temp_anom / 4.0 * 15.0)
        if temp_anom >= 2:
            reasons.append(f"Temperatures are running {temp_anom} degrees above the recent mean.")

    # 30-day rainfall deficit (up to 15). Below ~30 mm/month is meaningfully dry.
    if rain_30d is not None and rain_30d < 30:
        score += (30 - rain_30d) / 30.0 * 15.0
        reasons.append(f"Only {rain_30d} mm of rain over the past 30 days.")

    if not reasons:
        reasons.append("No significant drought stressors detected.")

    score = max(0.0, min(100.0, score))
    level = _level(score, [(80, "Extreme"), (60, "High"), (40, "Moderate"), (20, "Low"), (0, "Very Low")])
    return {"score": round(score, 1), "level": level, "reasons": reasons}


def basin_health(metrics: dict, flood: dict, drought: dict) -> dict:
    """Composite 0-100 health: start at 100, subtract weighted risk + stress."""
    score = 100.0

    # The dominant hydrological risk weighs most.
    score -= (flood.get("score", 0) or 0) * 0.45
    score -= (drought.get("score", 0) or 0) * 0.45

    # Extra stress factors independent of the two risk composites.
    temp_anom = metrics.get("temp_anomaly")
    if temp_anom is not None and temp_anom > 2:
        score -= min(8.0, (temp_anom - 2) * 2.0)

    soil = metrics.get("soil_wetness")
    if soil is not None and soil < 0.25:
        score -= 6.0

    score = max(0.0, min(100.0, score))
    color = "good" if score >= 70 else ("warn" if score >= 45 else "critical")
    return {"score": round(score, 1), "color": color}


def build_insights(metrics: dict, flood: dict, drought: dict) -> list[dict]:
    """Human-readable sentences with confidence 0.6-0.95, grounded in the numbers."""
    insights: list[dict] = []
    sparse = (metrics.get("days_observed") or 0) < 20
    base_conf = 0.72 if sparse else 0.9

    # Rainfall change vs prior week.
    change = metrics.get("rain_change_pct")
    rain_7d = metrics.get("rain_7d")
    if change is not None and metrics.get("rain_prev7d"):
        direction = "increased" if change >= 0 else "decreased"
        insights.append({
            "text": f"Rainfall {direction} {abs(change)}% versus the prior week "
                    f"({rain_7d} mm over the last 7 days).",
            "confidence": round(min(0.95, base_conf), 2),
        })
    elif rain_7d is not None:
        insights.append({
            "text": f"{rain_7d} mm of rain fell over the last 7 days.",
            "confidence": round(base_conf - 0.05, 2),
        })

    # Soil moisture trend.
    soil = metrics.get("soil_wetness")
    trend = metrics.get("soil_trend")
    if soil is not None and trend in ("rising", "falling", "stable"):
        if trend == "rising":
            phrase = "Soil moisture is recovering"
        elif trend == "falling":
            phrase = "Soil moisture is declining"
        else:
            phrase = "Soil moisture is holding steady"
        insights.append({
            "text": f"{phrase} (root-zone wetness {soil}).",
            "confidence": round(base_conf - 0.03, 2),
        })

    # Flood assessment.
    if flood.get("level") in ("Moderate", "High", "Critical"):
        insights.append({
            "text": f"Flood probability is elevated: {flood['reasons'][0].lower() if flood.get('reasons') else 'recent rain intensity.'}",
            "confidence": round(min(0.9, base_conf), 2),
        })

    # Drought assessment.
    if drought.get("level") in ("Moderate", "High", "Extreme"):
        streak = metrics.get("dry_day_streak")
        insights.append({
            "text": f"Drought stress is building with a {streak}-day dry streak and "
                    f"declining moisture.",
            "confidence": round(min(0.9, base_conf), 2),
        })

    # Temperature anomaly.
    anom = metrics.get("temp_anomaly")
    if anom is not None and abs(anom) >= 1.5:
        hotter = anom > 0
        insights.append({
            "text": f"Temperatures are {abs(anom)} degrees {'above' if hotter else 'below'} "
                    f"the recent average, {'raising' if hotter else 'easing'} evaporative demand.",
            "confidence": round(base_conf - 0.1, 2),
        })

    # Guarantee at least one insight even in the quietest basin.
    if not insights:
        insights.append({
            "text": "Conditions are stable with no significant hydrological stress detected.",
            "confidence": round(base_conf - 0.15, 2),
        })

    # Clamp all confidences into the required 0.6-0.95 band.
    for ins in insights:
        ins["confidence"] = max(0.6, min(0.95, ins["confidence"]))
    return insights
