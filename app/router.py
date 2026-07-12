"""
Intent router: turns a natural-language question into a call against the
analytics layer (analytics/*), which computes business metrics with pandas.
The LLM never sees raw dataframe rows - it receives the AnalyticsResult
envelope (executive metrics, statistics, summary facts) and only narrates.

This stays rule-based (not LLM function-calling) so the demo doesn't depend
on a small local model reliably emitting tool calls under time pressure.
"""

from __future__ import annotations

import re
from typing import Optional

from analytics import comparison, country, forecast, industry, portfolio, prioritization, pwi, risk
from analytics.base import AnalyticsResult
from engine import scoring

_KNOWN_COUNTRIES: Optional[list[str]] = None
_KNOWN_INDUSTRIES: Optional[list[str]] = None


def _countries() -> list[str]:
    global _KNOWN_COUNTRIES
    if _KNOWN_COUNTRIES is None:
        _KNOWN_COUNTRIES = sorted(scoring.load_sites()["Country"].dropna().unique().tolist())
    return _KNOWN_COUNTRIES


def _industries() -> list[str]:
    global _KNOWN_INDUSTRIES
    if _KNOWN_INDUSTRIES is None:
        _KNOWN_INDUSTRIES = sorted(scoring.load_sites()["industry"].dropna().unique().tolist())
    return _KNOWN_INDUSTRIES


FIELD_KEYWORDS = {
    "flood": "Physical Flood",
    "scarcity": "Physical Scarcity",
    "water stress": "Water Stress",
    "stress": "Water Stress",
    "regulatory": "Regulatory Overall",
    "infrastructure": "Infrastructure Overall",
    "reputation": "Reputational Overall",
    "quality": "riskPhysicalQuality",
}


def _detect_field(q: str) -> Optional[str]:
    for kw, field in FIELD_KEYWORDS.items():
        if kw in q:
            return field
    return None


def _detect_top_n(q: str, default: int = 10) -> int:
    m = re.search(r"top\s+(\d+)", q)
    return int(m.group(1)) if m else default


def classify_and_dispatch(question: str) -> AnalyticsResult | dict:
    """Returns an AnalyticsResult, or {"intent": "rag_only"} for methodology questions."""
    q = question.lower().strip()
    field = _detect_field(q)

    # --- PWI methodology / worked example ---
    if "pwi" in q or "positive water impact" in q:
        return pwi.pwi_analysis()

    # --- off-track / at-risk sites ---
    if "off-track" in q or "off track" in q or "at risk" in q or "underperform" in q:
        return prioritization.off_track_analysis()

    # --- head-to-head comparison (countries or industries) ---
    mentioned_countries = [c for c in _countries() if c.lower() in q]
    mentioned_industries = [i for i in _industries() if i.lower() in q]
    if "compar" in q or " vs " in q or "versus" in q:
        if len(mentioned_countries) >= 2:
            return comparison.compare_groups("Country", mentioned_countries)
        if len(mentioned_industries) >= 2:
            return comparison.compare_groups("industry", mentioned_industries)

    # --- forward-looking scenario / what-if ---
    if any(w in q for w in ["predict", "forecast", "2030", "2050", "future", "scenario", "what if", "trend"]):
        return forecast.scenario_outlook(metric=field or "Water Stress")

    # --- country-level analysis ---
    if "countr" in q or "region" in q or "geograph" in q:
        return country.country_analysis(metric=field or "Overall Risk")

    # --- industry-level analysis ---
    if "industr" in q or "sector" in q:
        return industry.industry_analysis(metric=field or "Overall Risk")

    # --- single risk dimension deep dive (site level) ---
    if field:
        return risk.dimension_analysis(field, top_n=_detect_top_n(q))

    # --- investment prioritization ---
    if any(w in q for w in ["prioriti", "rank", "invest", "which sites should", "where should"]):
        target_country = mentioned_countries[0] if mentioned_countries else None
        return prioritization.investment_priorities(top_n=_detect_top_n(q), country=target_country)

    # --- portfolio overview ---
    if any(w in q for w in ["portfolio", "overview", "summary", "how many sites", "health check"]):
        return portfolio.portfolio_analysis()

    # --- fallback: definitional/methodology question -> RAG only, no analytics call ---
    return {"intent": "rag_only"}
