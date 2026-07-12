"""Single-risk-dimension deep dive (flood, scarcity, stress, quality, ...)."""

from __future__ import annotations

from analytics.base import (
    ELEVATED_THRESHOLD,
    FIELD_LABELS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    dist_stats,
    load_sites,
    pct,
    sites_citation,
    tier_distribution,
)


def dimension_analysis(metric: str, top_n: int = 10) -> AnalyticsResult:
    df = load_sites()
    label = FIELD_LABELS.get(metric, metric)
    stats = dist_stats(df[metric])
    severe = df[df[metric] >= SEVERE_THRESHOLD]
    elevated = df[df[metric] >= ELEVATED_THRESHOLD]

    top_sites = df.sort_values(metric, ascending=False).head(top_n)
    country_hotspots = (
        df.groupby("Country")[metric].mean().round(2).nlargest(3).to_dict()
    )
    industry_hotspots = (
        df.groupby("industry")[metric].mean().round(2).nlargest(3).to_dict()
    )
    severe_by_country = severe.groupby("Country").size().sort_values(ascending=False)

    score_counts = df[metric].value_counts().sort_index()
    histogram = [{"score": int(k), "sites": int(v)} for k, v in score_counts.items()]

    rankings = top_sites[["Site ID", "Country", "industry", metric, "Overall Risk"]].to_dict("records")

    return AnalyticsResult(
        intent=f"dimension_analysis:{metric}",
        executive_metrics={
            f"Portfolio Avg {label}": stats["mean"],
            "Severe Sites (score >= 4)": int(len(severe)),
            "Share of Portfolio Severe": f"{pct(len(severe), len(df))}%",
            "Top Hotspot Country": severe_by_country.index[0] if len(severe_by_country) else "n/a",
            "Elevated or Worse (score >= 3)": int(len(elevated)),
        },
        statistics={
            f"{label} distribution": stats,
            "Risk tier breakdown": tier_distribution(df[metric]),
            "Top country hotspots (avg score)": country_hotspots,
            "Top industry hotspots (avg score)": industry_hotspots,
        },
        rankings=rankings,
        summary={
            "metric": label,
            "portfolio_avg": stats["mean"],
            "severe_sites": int(len(severe)),
            "severe_share_pct": pct(len(severe), len(df)),
            "elevated_sites": int(len(elevated)),
            "country_hotspots": country_hotspots,
            "industry_hotspots": industry_hotspots,
            "worst_sites": rankings[:5],
        },
        visualization_data=[
            {
                "type": "bar",
                "title": f"Top {top_n} sites by {label}",
                "data": rankings,
                "x": "Site ID",
                "y": metric,
            },
            {
                "type": "bar",
                "title": f"{label} score distribution (site counts)",
                "data": histogram,
                "x": "score",
                "y": "sites",
            },
            {
                "type": "pie",
                "title": f"Severe {label.lower()} sites by country",
                "data": [{"Country": k, "sites": int(v)} for k, v in severe_by_country.head(8).items()],
                "names": "Country",
                "values": "sites",
            },
        ],
        recommendations_input={
            "focus_metric": label,
            "focus_countries": list(country_hotspots),
            "focus_industries": list(industry_hotspots),
            "severe_share_pct": pct(len(severe), len(df)),
        },
        citation=sites_citation(
            formula=(
                f"descriptive stats + sort_values('{metric}') over 648 sites; "
                f"severe = score >= {SEVERE_THRESHOLD}, elevated = score >= {ELEVATED_THRESHOLD} (workbook tiers)"
            ),
            assumptions="Direct aggregation of the provided 1-5 risk scores; no derived modeling.",
        ),
    )
