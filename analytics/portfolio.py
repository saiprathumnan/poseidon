"""Whole-portfolio health check: the default 'give me an overview' analysis."""

from __future__ import annotations

from analytics.base import (
    FIELD_LABELS,
    RISK_FIELDS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    dist_stats,
    load_sites,
    pct,
    sites_citation,
    tier_distribution,
)


def portfolio_analysis(top_n: int = 10) -> AnalyticsResult:
    df = load_sites()
    severe = df[df["Overall Risk"] >= SEVERE_THRESHOLD]

    field_means = {
        FIELD_LABELS.get(f, f): round(float(df[f].mean()), 2) for f in RISK_FIELDS
    }
    worst_dimension = max(field_means, key=field_means.get)
    by_country_severe = severe.groupby("Country").size().sort_values(ascending=False)
    worst_country = by_country_severe.index[0] if len(by_country_severe) else "n/a"
    worst_industry = (
        severe["industry"].value_counts().idxmax() if len(severe) else "n/a"
    )
    country_counts = df.groupby("Country").size().sort_values(ascending=False)

    top_sites = (
        df.sort_values("Overall Risk", ascending=False)
        .head(top_n)[["Site ID", "Country", "industry", "Overall Risk", "Water Stress"]]
        .to_dict("records")
    )

    return AnalyticsResult(
        intent="portfolio_analysis",
        executive_metrics={
            "Total Sites": int(len(df)),
            "Countries": int(df["Country"].nunique()),
            "Avg Overall Risk": round(float(df["Overall Risk"].mean()), 2),
            "Severe Sites (Overall Risk >= 4)": int(len(severe)),
            "Severe Share": f"{pct(len(severe), len(df))}%",
        },
        statistics={
            "Overall Risk distribution": dist_stats(df["Overall Risk"]),
            "Risk tier breakdown": tier_distribution(df["Overall Risk"]),
            "Average score by dimension": field_means,
            "Largest country footprints": country_counts.head(5).astype(int).to_dict(),
        },
        rankings=top_sites,
        summary={
            "total_sites": int(len(df)),
            "countries": int(df["Country"].nunique()),
            "industries": int(df["industry"].nunique()),
            "avg_overall_risk": round(float(df["Overall Risk"].mean()), 2),
            "severe_sites": int(len(severe)),
            "severe_share_pct": pct(len(severe), len(df)),
            "worst_dimension": worst_dimension,
            "worst_dimension_avg": field_means[worst_dimension],
            "severe_epicenter_country": worst_country,
            "severe_epicenter_industry": worst_industry,
        },
        visualization_data=[
            {
                "type": "pie",
                "title": "Portfolio risk tier breakdown",
                "data": [{"tier": k, "sites": v} for k, v in tier_distribution(df["Overall Risk"]).items()],
                "names": "tier",
                "values": "sites",
            },
            {
                "type": "bar",
                "title": "Average score by risk dimension",
                "data": [{"dimension": k, "avg_score": v} for k, v in field_means.items()],
                "x": "dimension",
                "y": "avg_score",
            },
            {
                "type": "choropleth",
                "title": "Average Overall Risk by country",
                "data": df.groupby("Country")["Overall Risk"].mean().round(2).reset_index().to_dict("records"),
                "locations": "Country",
                "values": "Overall Risk",
            },
        ],
        recommendations_input={
            "weakest_dimension": worst_dimension,
            "severe_epicenter": f"{worst_country} / {worst_industry}",
            "severe_share_pct": pct(len(severe), len(df)),
        },
        citation=sites_citation(
            formula=(
                "descriptive statistics over all 648 sites; severe = Overall Risk >= "
                f"{SEVERE_THRESHOLD}; tiering per workbook '0. WRI Integration' thresholds"
            ),
            assumptions="No filtering applied; unweighted means.",
        ),
    )
