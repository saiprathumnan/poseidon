"""
Forward-looking scenario stress test.

The 648-site sample is a single snapshot: it has no historical months and no
2030/2050 projection columns, so an honest engine cannot 'predict' future risk
from it (evidence discipline: no source, no number). What it CAN do is a
transparent sensitivity analysis: apply a stated uplift to one risk dimension
and recompute exposure deterministically. Every output is labeled as a what-if
scenario, never a forecast of what will happen.
"""

from __future__ import annotations

from analytics.base import (
    FIELD_LABELS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    load_sites,
    pct,
    sites_citation,
)


def scenario_outlook(metric: str = "Water Stress", uplift: int = 1) -> AnalyticsResult:
    df = load_sites()
    label = FIELD_LABELS.get(metric, metric)

    current = df[metric]
    stressed = (current + uplift).clip(upper=5)

    severe_now = int((current >= SEVERE_THRESHOLD).sum())
    severe_scenario = int((stressed >= SEVERE_THRESHOLD).sum())
    newly_severe_mask = (current < SEVERE_THRESHOLD) & (stressed >= SEVERE_THRESHOLD)
    newly_severe = df[newly_severe_mask]

    by_country = (
        df.assign(now=(current >= SEVERE_THRESHOLD), scenario=(stressed >= SEVERE_THRESHOLD))
        .groupby("Country")[["now", "scenario"]]
        .sum()
        .astype(int)
    )
    by_country["added"] = by_country["scenario"] - by_country["now"]
    movers = by_country.sort_values("added", ascending=False)

    newly_by_industry = newly_severe["industry"].value_counts().to_dict()
    rankings = (
        newly_severe.sort_values(metric, ascending=False)
        .head(15)[["Site ID", "Country", "industry", metric, "Overall Risk"]]
        .rename(columns={metric: f"current {label}"})
        .to_dict("records")
    )

    chart_rows = [
        {"Country": c, "phase": "Today", "severe_sites": int(r["now"])}
        for c, r in movers.head(8).iterrows()
    ] + [
        {"Country": c, "phase": f"Scenario (+{uplift})", "severe_sites": int(r["scenario"])}
        for c, r in movers.head(8).iterrows()
    ]

    return AnalyticsResult(
        intent=f"scenario_outlook:{metric}+{uplift}",
        executive_metrics={
            f"Severe {label} Sites Today": severe_now,
            f"Severe Under +{uplift} Scenario": severe_scenario,
            "Sites That Would Tip Over": int(newly_severe_mask.sum()),
            "Most Exposed Country": movers.index[0] if len(movers) else "n/a",
            "Scenario Severe Share": f"{pct(severe_scenario, len(df))}%",
        },
        statistics={
            "Scenario definition": f"every site's {label} +{uplift} point (capped at 5); NOT a prediction",
            "Severe sites today vs scenario": {"today": severe_now, "scenario": severe_scenario},
            "New severe sites by country (top 5)": movers["added"].head(5).astype(int).to_dict(),
            "New severe sites by industry": newly_by_industry,
        },
        rankings=rankings,
        summary={
            "scenario": f"{label} +{uplift} point stress test",
            "severe_today": severe_now,
            "severe_scenario": severe_scenario,
            "tipping_sites": int(newly_severe_mask.sum()),
            "most_exposed_country": movers.index[0] if len(movers) else None,
            "most_exposed_country_added": int(movers["added"].iloc[0]) if len(movers) else 0,
            "data_limitation": "dataset is a single snapshot with no projection columns; this is a transparent what-if, not a forecast",
        },
        visualization_data=[
            {
                "type": "grouped_bar",
                "title": f"Severe {label.lower()} sites: today vs +{uplift} scenario",
                "data": chart_rows,
                "x": "Country",
                "y": "severe_sites",
                "color": "phase",
            },
            {
                "type": "table",
                "title": "Sites that would tip into severe under the scenario",
                "data": rankings,
            },
        ],
        recommendations_input={
            "watchlist_country": movers.index[0] if len(movers) else None,
            "watchlist_size": int(newly_severe_mask.sum()),
            "hedging_note": "sites 1 point below severe today are the cheapest resilience wins",
        },
        citation=sites_citation(
            formula=(
                f"scenario = clip({metric} + {uplift}, max 5); severe = score >= {SEVERE_THRESHOLD}; "
                "compare severe counts today vs scenario"
            ),
            assumptions=(
                "ILLUSTRATIVE WHAT-IF, not a forecast: the sample data has no historical or "
                "2030/2050 projection fields, so a uniform +1 uplift is used as a transparent "
                "sensitivity probe. Real projections (e.g. WRI Aqueduct BAU-2030/2050 layers) "
                "would replace the uplift in Phase 2."
            ),
            confidence="Low (scenario construct) / High (arithmetic given the scenario)",
        ),
    )
