"""Head-to-head comparison of countries (or industries) across all risk dimensions."""

from __future__ import annotations

from analytics.base import (
    FIELD_LABELS,
    RISK_FIELDS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    load_sites,
    pct,
    sites_citation,
)

COMPARE_FIELDS = [
    "Overall Risk",
    "Physical Flood",
    "Physical Scarcity",
    "Water Stress",
    "riskPhysicalQuality",
    "Regulatory Overall",
    "Infrastructure Overall",
]


def compare_groups(group_col: str, values: list[str]) -> AnalyticsResult:
    df = load_sites()
    subset = df[df[group_col].str.lower().isin([v.lower() for v in values])]
    canonical = sorted(subset[group_col].unique().tolist())

    means = subset.groupby(group_col)[COMPARE_FIELDS].mean().round(2)
    counts = subset.groupby(group_col).size()
    severe_counts = subset[subset["Overall Risk"] >= SEVERE_THRESHOLD].groupby(group_col).size()

    # Per-dimension winner (= higher risk) and gap, so the LLM narrates real deltas.
    gaps = {}
    for f in COMPARE_FIELDS:
        col = means[f]
        worst = col.idxmax()
        gaps[FIELD_LABELS.get(f, f)] = {
            "higher_risk": worst,
            "scores": {g: float(col[g]) for g in canonical},
            "gap": round(float(col.max() - col.min()), 2),
        }

    overall = means["Overall Risk"]
    riskier = overall.idxmax()
    safer = overall.idxmin()

    long_rows = [
        {"group": g, "risk_dimension": FIELD_LABELS.get(f, f), "avg_score": float(means.loc[g, f])}
        for g in canonical
        for f in COMPARE_FIELDS
    ]
    rankings = [
        {
            group_col: g,
            "sites": int(counts.get(g, 0)),
            "severe_sites": int(severe_counts.get(g, 0)),
            **{FIELD_LABELS.get(f, f): float(means.loc[g, f]) for f in COMPARE_FIELDS},
        }
        for g in canonical
    ]

    biggest = max(gaps.items(), key=lambda kv: kv[1]["gap"])

    return AnalyticsResult(
        intent=f"comparison:{group_col}:{'|'.join(canonical)}",
        executive_metrics={
            "Higher Overall Risk": riskier,
            f"{riskier} Avg Overall Risk": float(overall[riskier]),
            f"{safer} Avg Overall Risk": float(overall[safer]),
            "Widest Gap": f"{biggest[0]} ({biggest[1]['gap']} pts)",
        },
        statistics={
            "Sites in scope": {g: int(counts.get(g, 0)) for g in canonical},
            "Severe sites (Overall Risk >= 4)": {g: int(severe_counts.get(g, 0)) for g in canonical},
            "Per-dimension comparison": gaps,
        },
        rankings=rankings,
        summary={
            "compared": canonical,
            "riskier_overall": riskier,
            "overall_scores": {g: float(overall[g]) for g in canonical},
            "biggest_gap_dimension": biggest[0],
            "biggest_gap": biggest[1],
            "per_dimension": gaps,
        },
        visualization_data=[
            {
                "type": "grouped_bar",
                "title": f"Risk profile: {' vs '.join(canonical)}",
                "data": long_rows,
                "x": "risk_dimension",
                "y": "avg_score",
                "color": "group",
            },
        ],
        recommendations_input={
            "riskier_overall": riskier,
            "focus_dimension": biggest[0],
            "focus_gap": biggest[1]["gap"],
        },
        citation=sites_citation(
            formula=f"mean(risk fields) grouped by {group_col} over {canonical}; gap = max - min of group means",
            assumptions="Unweighted arithmetic means per group; all scores on the provided 1-5 scale.",
        ),
    )
