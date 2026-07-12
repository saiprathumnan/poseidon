"""
POSEIDON deterministic scoring engine.

Every function here returns numbers *and* a citation dict (source, formula,
assumptions, confidence, timestamp) so the copilot never has to invent a
number - it calls these functions and reports what they return, verbatim.
This is the "evidence discipline" rule from the hackathon rules, applied
literally: unsupported numbers don't score, so the LLM is not allowed to
compute PWI/risk numbers itself, only this module is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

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

# Default prioritization weights, adapted from the workbook's "2. Site Prioritization"
# sheet (Risk 0.30 / Validated Risk 0.25 / Employees 0.15 / Production 0.15 /
# Local Water Stress 0.10 / WASH Gap 0.05). The sample dataset has no employee,
# production, or WASH-gap fields, so those three weights are redistributed onto
# the risk dimensions we do have data for. This redistribution is stated
# explicitly in every citation below - never silently assumed.
DEFAULT_WEIGHTS = {
    "Overall Risk": 0.35,
    "Water Stress": 0.20,
    "Physical Flood": 0.15,
    "Physical Scarcity": 0.10,
    "Regulatory Overall": 0.10,
    "Infrastructure Overall": 0.05,
    "Reputational Overall": 0.05,
}


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass
class Citation:
    source: str
    formula: str
    assumptions: str
    confidence: str  # High / Medium / Low
    timestamp: str = field(default_factory=_ts)

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "formula": self.formula,
            "assumptions": self.assumptions,
            "confidence": self.confidence,
            "timestamp": self.timestamp,
        }


SITES_CITATION = Citation(
    source="Water Stewardship Module_Hydris_Nitin.xlsx -> 'Hydris Basin Sample Data' sheet (648 rows)",
    formula="n/a - raw provided data",
    assumptions="Anonymized sample sites, provided for testing/validation only per the workbook's own '0. WRI Integration' sheet note.",
    confidence="High (provided ground-truth sample; not live-sensor data)",
)


def load_sites() -> pd.DataFrame:
    return pd.read_parquet(DATA_DIR / "sites.parquet")


def risk_tier(score: Optional[float]) -> str:
    """Same bucketing thresholds as workbook sheet '0. WRI Integration', cell O32."""
    if score is None or pd.isna(score):
        return "UNKNOWN"
    if score >= 4:
        return "EXTREMELY HIGH"
    if score >= 3:
        return "HIGH"
    if score >= 2:
        return "MEDIUM-HIGH"
    if score >= 1:
        return "LOW-MEDIUM"
    return "LOW"


def rank_sites(
    df: Optional[pd.DataFrame] = None,
    weights: Optional[dict] = None,
    top_n: int = 10,
    country: Optional[str] = None,
    industry: Optional[str] = None,
) -> tuple[pd.DataFrame, dict]:
    """Weighted multi-criteria site ranking - the PS-2 'user-adjustable weights' requirement."""
    df = load_sites() if df is None else df.copy()
    w = weights or DEFAULT_WEIGHTS
    total_w = sum(w.values())
    if abs(total_w - 1.0) > 1e-6:
        w = {k: v / total_w for k, v in w.items()}  # normalize so weights always sum to 1

    if country:
        df = df[df["Country"].str.lower() == country.lower()]
    if industry:
        df = df[df["industry"].str.lower() == industry.lower()]

    df = df.copy()
    df["priority_score"] = sum(df[col].fillna(0) * wt for col, wt in w.items() if col in df.columns)
    df["risk_tier"] = df["Overall Risk"].apply(risk_tier)
    df = df.sort_values("priority_score", ascending=False)
    df["rank"] = range(1, len(df) + 1)

    result = df.head(top_n)[
        ["rank", "Site ID", "Country", "industry", "Overall Risk", "risk_tier", "priority_score"]
    ]

    citation = Citation(
        source=SITES_CITATION.source,
        formula="priority_score = " + " + ".join(f"{col}*{wt:.2f}" for col, wt in w.items()),
        assumptions=(
            "Weights adapted from the workbook's Site Prioritization sheet (Risk 30% / "
            "ValidatedRisk 25% / Employees 15% / Production 15% / LocalWaterStress 10% / "
            "WASHGap 5%). This sample dataset has no employee, production, or WASH-gap fields, "
            "so those three weights (35% total) were redistributed across the risk dimensions "
            "actually present. User-adjustable - pass a `weights` dict to override."
        ),
        confidence="Medium (ranking logic is transparent and adjustable; underlying weights are a documented adaptation, not the original formula verbatim)",
    ).as_dict()

    return result, citation


def compare(
    group_col: str,
    values: list[str],
    df: Optional[pd.DataFrame] = None,
) -> tuple[pd.DataFrame, dict]:
    """Compare risk profiles across countries or industries."""
    df = load_sites() if df is None else df.copy()
    mask = df[group_col].str.lower().isin([v.lower() for v in values])
    subset = df[mask]
    summary = (
        subset.groupby(group_col)[RISK_FIELDS]
        .mean(numeric_only=True)
        .round(2)
    )
    summary["site_count"] = subset.groupby(group_col).size()
    citation = Citation(
        source=SITES_CITATION.source,
        formula=f"mean(risk fields) grouped by {group_col}, over sites where {group_col} in {values}",
        assumptions="Simple arithmetic mean per group across all listed risk fields (1-5 scale each).",
        confidence="High (direct aggregation of provided data, no modeling assumptions)",
    ).as_dict()
    return summary.reset_index(), citation


def top_by_field(
    field_name: str,
    n: int = 10,
    ascending: bool = False,
    df: Optional[pd.DataFrame] = None,
) -> tuple[pd.DataFrame, dict]:
    """e.g. 'which sites have the highest flood risk' -> top_by_field('Physical Flood', 10)."""
    df = load_sites() if df is None else df.copy()
    if field_name not in df.columns:
        raise ValueError(f"Unknown field '{field_name}'. Available: {RISK_FIELDS}")
    result = df.sort_values(field_name, ascending=ascending).head(n)[
        ["Site ID", "Country", "industry", field_name, "Overall Risk"]
    ]
    citation = Citation(
        source=SITES_CITATION.source,
        formula=f"sort_values('{field_name}', ascending={ascending}).head({n})",
        assumptions="Direct sort on the provided field, no derived scoring.",
        confidence="High",
    ).as_dict()
    return result, citation


def portfolio_summary(df: Optional[pd.DataFrame] = None) -> tuple[dict, dict]:
    df = load_sites() if df is None else df.copy()
    summary = {
        "total_sites": int(len(df)),
        "countries": int(df["Country"].nunique()),
        "avg_overall_risk": round(float(df["Overall Risk"].mean()), 2),
        "sites_extremely_high_or_high_risk": int(
            df["Overall Risk"].apply(lambda s: risk_tier(s) in ("EXTREMELY HIGH", "HIGH")).sum()
        ),
        "top_industry": df["industry"].value_counts().idxmax(),
        "avg_water_stress": round(float(df["Water Stress"].mean()), 2),
    }
    citation = Citation(
        source=SITES_CITATION.source,
        formula="descriptive statistics over all 648 sites",
        assumptions="No filtering applied.",
        confidence="High",
    ).as_dict()
    return summary, citation


# ---------------------------------------------------------------------------
# PWI Quantification Engine (PS-3) - exact formulas from PWI_Methodology_and_
# Calculation_Guide.docx, run against ONE clearly-labeled illustrative worked
# example, because the 648-site sample provides risk data only - it has no
# withdrawal/discharge/employee/TSS-N-P fields, so real per-site PWI numbers
# cannot be honestly computed from it (evidence discipline: no source, no
# number). The Methodology Guide itself defers to "the supplied synthetic
# dataset" for a worked example - this is that worked example, built the same
# way, with every input labeled as illustrative.
# ---------------------------------------------------------------------------

WORKED_EXAMPLE_INPUTS = {
    "site_name": "Illustrative Example Site (Textile, Vietnam) - NOT one of the 648 real sample sites",
    "freshwater_withdrawal_l_per_year": 48_000_000,
    "wastewater_discharged_l_per_year": 33_600_000,
    "recycled_reclaimed_rainwater_l_per_year": 4_200_000,   # -> P1 Availability benefit
    "subbasin_offset_l_per_year": 6_000_000,                # -> P2 Availability benefit
    "basin_offset_l_per_year": 5_500_000,                   # -> P3 Availability benefit
    "employees": 1_200,
    "avg_family_size": 4,
    "influent_tss_mg_l": 420, "effluent_tss_mg_l": 38,
    "influent_tn_mg_l": 55, "effluent_tn_mg_l": 9,
    "influent_tp_mg_l": 12, "effluent_tp_mg_l": 2,
}


def pwi_worked_example(inputs: Optional[dict] = None) -> tuple[dict, dict]:
    d = dict(WORKED_EXAMPLE_INPUTS)
    if inputs:
        d.update(inputs)

    replenishment_needed = d["freshwater_withdrawal_l_per_year"] - d["wastewater_discharged_l_per_year"]
    p1_avail_target = 0.20 * replenishment_needed
    p2_avail_target = 0.40 * replenishment_needed
    p3_avail_target = 0.40 * replenishment_needed

    def cap1(x):
        return min(x, 1.0)

    p1_avail = cap1(d["recycled_reclaimed_rainwater_l_per_year"] / p1_avail_target) if p1_avail_target else 0
    p2_avail = cap1(d["subbasin_offset_l_per_year"] / p2_avail_target) if p2_avail_target else 0
    p3_avail = cap1(d["basin_offset_l_per_year"] / p3_avail_target) if p3_avail_target else 0

    p1_access_target = d["employees"]
    p2_access_target = d["employees"] * ((d["avg_family_size"] - 1) / 2)
    p3_access_target = p2_access_target
    p1_access = 1.0  # required by supplier code of conduct, per Methodology Guide sec 5.3
    p2_access = cap1(1.0)  # illustrative: assume full sub-basin WASH programme delivered
    p3_access = cap1(0.8)  # illustrative: partial basin-wide WASH rollout

    def pollutant_removed_kg_per_month(influent_mg_l, effluent_mg_l, withdrawal_l_year):
        # Methodology Guide formula takes a DAILY withdrawal rate in m3/day (the /1,000,000
        # then *1,000 nets out to a mg/L -> kg/m3 conversion), then scales by 30.4375
        # (avg days/month). We only have an annual liters figure, so derive m3/day from it.
        withdrawal_m3_per_day = (withdrawal_l_year / 365) / 1000
        kg_per_day = ((influent_mg_l / 1_000_000 * 1000 * withdrawal_m3_per_day)
                      - (effluent_mg_l / 1_000_000 * 1000 * withdrawal_m3_per_day))
        return kg_per_day * 30.4375

    tss_kg = pollutant_removed_kg_per_month(d["influent_tss_mg_l"], d["effluent_tss_mg_l"], d["freshwater_withdrawal_l_per_year"])
    tn_kg = pollutant_removed_kg_per_month(d["influent_tn_mg_l"], d["effluent_tn_mg_l"], d["freshwater_withdrawal_l_per_year"])
    tp_kg = pollutant_removed_kg_per_month(d["influent_tp_mg_l"], d["effluent_tp_mg_l"], d["freshwater_withdrawal_l_per_year"])

    pct_reduction = (
        (d["influent_tss_mg_l"] - d["effluent_tss_mg_l"])
        + (d["influent_tn_mg_l"] - d["effluent_tn_mg_l"])
        + (d["influent_tp_mg_l"] - d["effluent_tp_mg_l"])
    ) / (d["influent_tss_mg_l"] + d["influent_tn_mg_l"] + d["influent_tp_mg_l"]) * 100

    p1_quality = cap1(pct_reduction / 90)
    p2_quality = cap1(pct_reduction / 95)
    p3_quality = cap1(pct_reduction / 100)

    def pillar(avail, access, quality):
        return round(avail * 0.40 + access * 0.30 + quality * 0.30, 4)

    p1_pillar = pillar(p1_avail, p1_access, p1_quality)
    p2_pillar = pillar(p2_avail, p2_access, p2_quality)
    p3_pillar = pillar(p3_avail, p3_access, p3_quality)
    site_pwi_score = round((p1_pillar + p2_pillar + p3_pillar) / 3, 4)

    result = {
        "inputs": d,
        "replenishment_needed_l_per_year": replenishment_needed,
        "cells": {
            "P1_Site": {"availability": round(p1_avail, 3), "accessibility": round(p1_access, 3), "quality": round(p1_quality, 3), "pillar_score": p1_pillar},
            "P2_SubBasin": {"availability": round(p2_avail, 3), "accessibility": round(p2_access, 3), "quality": round(p2_quality, 3), "pillar_score": p2_pillar},
            "P3_Basin": {"availability": round(p3_avail, 3), "accessibility": round(p3_access, 3), "quality": round(p3_quality, 3), "pillar_score": p3_pillar},
        },
        "pollutant_removed_kg_per_month": {"TSS": round(tss_kg, 1), "Total-N": round(tn_kg, 1), "Total-P": round(tp_kg, 1)},
        "pct_pollutant_reduction": round(pct_reduction, 1),
        "site_pwi_score": site_pwi_score,
    }

    citation = Citation(
        source="PWI_Methodology_and_Calculation_Guide.docx, sections 4-5 (formulas transcribed verbatim)",
        formula=(
            "Replenishment Needed = Withdrawal - Discharge; P1/P2/P3 Availability targets = "
            "20%/40%/40% of Replenishment Needed; Cell score = benefit/target (capped 1.0); "
            "Pillar score = Availability*0.40 + Accessibility*0.30 + Quality*0.30; "
            "Site PWI = mean(P1, P2, P3)"
        ),
        assumptions=(
            "ALL INPUT NUMBERS ARE ILLUSTRATIVE, not measured - this is a worked example built the "
            "same way the Methodology Guide itself defers to a 'supplied synthetic dataset', because "
            "the real 648-site sample has no withdrawal/discharge/employee/TSS-N-P data. "
            "P2/P3 accessibility coverage (100%/80%) is an illustrative assumption, not derived. "
            "The pollutant-removal formula's 'Freshwater Withdrawal' term is a daily m3/day rate; "
            "we only have an annual-liters input, so daily m3/day = (L/year / 365) / 1000 - stated "
            "here explicitly since the source doc doesn't spell out the withdrawal input's time basis."
        ),
        confidence="Low for absolute values (synthetic inputs) / High for formula correctness (verbatim from source doc)",
    ).as_dict()

    return result, citation
