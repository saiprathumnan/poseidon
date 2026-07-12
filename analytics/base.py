"""
Shared plumbing for the analytics layer.

Every analytics module computes business insights with pandas and returns an
AnalyticsResult envelope. No LLM code is allowed anywhere in this package -
the LLM downstream only narrates what these modules computed:

    executive_metrics     -> KPI cards on the dashboard
    statistics            -> "Important Statistics" section (rendered verbatim)
    rankings              -> tables
    summary               -> compact facts handed to the LLM to narrate
    visualization_data    -> chart specs consumed directly by the frontend
    recommendations_input -> computed facts the LLM turns into recommendations
    citation              -> source / formula / assumptions / confidence
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field

import pandas as pd

from engine.scoring import SITES_CITATION, Citation, load_sites, risk_tier  # noqa: F401

# Workbook tier thresholds ('0. WRI Integration' sheet): >=4 EXTREMELY HIGH, >=3 HIGH.
SEVERE_THRESHOLD = 4    # "severe" = score >= 4 (EXTREMELY HIGH tier)
ELEVATED_THRESHOLD = 3  # "elevated" = score >= 3 (HIGH tier or worse)

RISK_FIELDS = [
    "Overall Risk",
    "Physical Scarcity",
    "Physical Flood",
    "riskPhysicalQuality",
    "Physical Overall",
    "Regulatory Overall",
    "Infrastructure Overall",
    "Reputational Overall",
    "Water Stress",
]

# Human labels for raw column names, used in narrative and chart titles.
FIELD_LABELS = {
    "Overall Risk": "Overall Water Risk",
    "Physical Scarcity": "Physical Scarcity Risk",
    "Physical Flood": "Physical Flood Risk",
    "riskPhysicalQuality": "Water Quality Risk",
    "Physical Overall": "Overall Physical Risk",
    "Regulatory Overall": "Regulatory Risk",
    "Infrastructure Overall": "Infrastructure Risk",
    "Reputational Overall": "Reputational Risk",
    "Water Stress": "Baseline Water Stress",
}


@dataclass
class AnalyticsResult:
    intent: str
    executive_metrics: dict = dc_field(default_factory=dict)
    statistics: dict = dc_field(default_factory=dict)
    rankings: list = dc_field(default_factory=list)
    summary: dict = dc_field(default_factory=dict)
    visualization_data: list = dc_field(default_factory=list)
    recommendations_input: dict = dc_field(default_factory=dict)
    citation: dict = dc_field(default_factory=dict)


def pct(part: float, whole: float, digits: int = 1) -> float:
    return round(100.0 * part / whole, digits) if whole else 0.0


def dist_stats(series: pd.Series, digits: int = 2) -> dict:
    s = series.dropna()
    return {
        "mean": round(float(s.mean()), digits),
        "median": round(float(s.median()), digits),
        "std_dev": round(float(s.std()), digits),
        "min": round(float(s.min()), digits),
        "max": round(float(s.max()), digits),
    }


def tier_distribution(series: pd.Series) -> dict:
    """Site counts per workbook risk tier for any 1-5 scored field."""
    counts = series.apply(risk_tier).value_counts()
    order = ["EXTREMELY HIGH", "HIGH", "MEDIUM-HIGH", "LOW-MEDIUM", "LOW", "UNKNOWN"]
    return {t: int(counts.get(t, 0)) for t in order if counts.get(t, 0)}


def sites_citation(formula: str, assumptions: str, confidence: str = "High") -> dict:
    return Citation(
        source=SITES_CITATION.source,
        formula=formula,
        assumptions=assumptions,
        confidence=confidence,
    ).as_dict()
