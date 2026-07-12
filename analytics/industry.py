"""Industry-level analytics: which sectors concentrate portfolio water risk."""

from __future__ import annotations

import pandas as pd

from analytics.base import (
    FIELD_LABELS,
    RISK_FIELDS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    dist_stats,
    load_sites,
    pct,
    sites_citation,
)

PROFILE_FIELDS = ["Overall Risk", "Physical Flood", "Physical Scarcity", "Water Stress", "Regulatory Overall"]


def industry_analysis(metric: str = "Overall Risk") -> AnalyticsResult:
    df = load_sites()
    label = FIELD_LABELS.get(metric, metric)
    severe = df[df[metric] >= SEVERE_THRESHOLD]

    per_industry = (
        df.groupby("industry")
        .agg(
            avg_score=(metric, "mean"),
            site_count=(metric, "size"),
            severe_sites=(metric, lambda s: int((s >= SEVERE_THRESHOLD).sum())),
        )
        .round({"avg_score": 2})
        .sort_values(["avg_score", "severe_sites"], ascending=False)
        .reset_index()
    )
    per_industry["pct_of_portfolio_severe"] = per_industry["severe_sites"].apply(
        lambda n: pct(n, len(severe))
    )
    per_industry["rank"] = range(1, len(per_industry) + 1)
    leader = per_industry.iloc[0]

    # Risk profile per industry across the headline dimensions (for the grouped bar).
    profile = df.groupby("industry")[PROFILE_FIELDS].mean().round(2).reset_index()
    profile_long = profile.melt(id_vars="industry", var_name="risk_dimension", value_name="avg_score")
    profile_long["risk_dimension"] = profile_long["risk_dimension"].map(FIELD_LABELS)

    # Industry x country severe-site concentration (for the treemap).
    tree = (
        severe.groupby(["industry", "Country"]).size().reset_index(name="severe_sites")
        if len(severe)
        else pd.DataFrame(columns=["industry", "Country", "severe_sites"])
    )

    leader_countries = (
        severe[severe["industry"] == leader["industry"]]["Country"].value_counts().head(3).to_dict()
    )

    return AnalyticsResult(
        intent=f"industry_analysis:{metric}",
        executive_metrics={
            f"Highest-{label} Industry": leader["industry"],
            f"Avg {label} There": float(leader["avg_score"]),
            "Severe Sites There (score >= 4)": int(leader["severe_sites"]),
            "Share of Portfolio Severe Sites": f"{leader['pct_of_portfolio_severe']}%",
            "Industries Covered": int(df["industry"].nunique()),
        },
        statistics={
            f"Portfolio {label} distribution": dist_stats(df[metric]),
            "Avg score by industry": dict(zip(per_industry["industry"], per_industry["avg_score"])),
            "Severe sites by industry": dict(zip(per_industry["industry"], per_industry["severe_sites"].astype(int))),
        },
        rankings=per_industry[
            ["rank", "industry", "avg_score", "site_count", "severe_sites", "pct_of_portfolio_severe"]
        ].to_dict("records"),
        summary={
            "metric": label,
            "highest_industry": leader["industry"],
            "highest_industry_avg": float(leader["avg_score"]),
            "highest_industry_severe_sites": int(leader["severe_sites"]),
            "highest_industry_share_pct": float(leader["pct_of_portfolio_severe"]),
            "leader_top_countries": leader_countries,
            "industry_averages": dict(zip(per_industry["industry"], per_industry["avg_score"])),
        },
        visualization_data=[
            {
                "type": "grouped_bar",
                "title": "Risk profile by industry (avg score per dimension)",
                "data": profile_long.to_dict("records"),
                "x": "industry",
                "y": "avg_score",
                "color": "risk_dimension",
            },
            {
                "type": "treemap",
                "title": f"Severe {label.lower()} sites: industry x country concentration",
                "data": tree.to_dict("records"),
                "path": ["industry", "Country"],
                "values": "severe_sites",
            },
        ],
        recommendations_input={
            "priority_industry": leader["industry"],
            "priority_industry_share_pct": float(leader["pct_of_portfolio_severe"]),
            "priority_industry_countries": leader_countries,
        },
        citation=sites_citation(
            formula=(
                f"groupby(industry).mean over risk fields; severe = {metric} >= {SEVERE_THRESHOLD}; "
                "treemap counts severe sites per industry x country"
            ),
            assumptions="Industry averages are unweighted arithmetic means across that industry's sites.",
        ),
    )
