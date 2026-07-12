"""Country-level analytics: which geographies drive portfolio water risk."""

from __future__ import annotations

from analytics.base import (
    FIELD_LABELS,
    SEVERE_THRESHOLD,
    AnalyticsResult,
    dist_stats,
    load_sites,
    pct,
    sites_citation,
)


def country_analysis(metric: str = "Overall Risk", top_n: int = 10) -> AnalyticsResult:
    df = load_sites()
    label = FIELD_LABELS.get(metric, metric)
    severe = df[df[metric] >= SEVERE_THRESHOLD]

    per_country = (
        df.groupby("Country")
        .agg(
            avg_score=(metric, "mean"),
            max_score=(metric, "max"),
            site_count=(metric, "size"),
            severe_sites=(metric, lambda s: int((s >= SEVERE_THRESHOLD).sum())),
        )
        .round({"avg_score": 2})
        .sort_values(["avg_score", "severe_sites"], ascending=False)
        .reset_index()
    )
    per_country["pct_of_portfolio_severe"] = per_country["severe_sites"].apply(
        lambda n: pct(n, len(severe))
    )
    per_country["rank"] = range(1, len(per_country) + 1)

    leader = per_country.iloc[0]
    runner_up = per_country.iloc[1] if len(per_country) > 1 else leader
    leader_severe = severe[severe["Country"] == leader["Country"]]
    top_industry = (
        leader_severe["industry"].value_counts().idxmax() if len(leader_severe) else
        df[df["Country"] == leader["Country"]]["industry"].value_counts().idxmax()
    )
    top_sites = (
        df[df["Country"] == leader["Country"]]
        .sort_values(metric, ascending=False)
        .head(5)[["Site ID", "industry", metric, "Overall Risk"]]
        .to_dict("records")
    )

    pie_rows = per_country.nlargest(8, "severe_sites")[["Country", "severe_sites"]]
    other = int(per_country["severe_sites"].sum() - pie_rows["severe_sites"].sum())
    pie_data = pie_rows.to_dict("records") + ([{"Country": "Other", "severe_sites": other}] if other else [])

    return AnalyticsResult(
        intent=f"country_analysis:{metric}",
        executive_metrics={
            f"Highest-{label} Country": leader["Country"],
            f"Avg {label} There": float(leader["avg_score"]),
            "Severe Sites There (score >= 4)": int(leader["severe_sites"]),
            "Share of Portfolio Severe Sites": f"{leader['pct_of_portfolio_severe']}%",
            "Most Affected Industry": top_industry,
        },
        statistics={
            f"Portfolio {label} distribution (648 sites)": dist_stats(df[metric]),
            "Countries covered": int(df["Country"].nunique()),
            f"Severe sites portfolio-wide ({label} >= 4)": int(len(severe)),
            f"Country gap (No.1 vs No.2 avg {label})": round(
                float(leader["avg_score"] - runner_up["avg_score"]), 2
            ),
        },
        rankings=per_country.head(top_n)[
            ["rank", "Country", "avg_score", "max_score", "site_count", "severe_sites", "pct_of_portfolio_severe"]
        ].to_dict("records"),
        summary={
            "metric": label,
            "highest_country": leader["Country"],
            "highest_country_avg": float(leader["avg_score"]),
            "highest_country_severe_sites": int(leader["severe_sites"]),
            "highest_country_share_of_severe_pct": float(leader["pct_of_portfolio_severe"]),
            "runner_up": runner_up["Country"],
            "runner_up_avg": float(runner_up["avg_score"]),
            "portfolio_avg": dist_stats(df[metric])["mean"],
            "top_industry_in_leader": top_industry,
            "leader_top_sites": top_sites,
        },
        visualization_data=[
            {
                "type": "bar",
                "title": f"Average {label} by country",
                "data": per_country.head(top_n).to_dict("records"),
                "x": "Country",
                "y": "avg_score",
            },
            {
                "type": "choropleth",
                "title": f"{label} world heatmap (country averages)",
                "data": per_country[["Country", "avg_score"]].to_dict("records"),
                "locations": "Country",
                "values": "avg_score",
            },
            {
                "type": "pie",
                "title": f"Where the portfolio's severe {label.lower()} sites sit",
                "data": pie_data,
                "names": "Country",
                "values": "severe_sites",
            },
        ],
        recommendations_input={
            "priority_region": leader["Country"],
            "priority_region_share_pct": float(leader["pct_of_portfolio_severe"]),
            "priority_industry": top_industry,
            "second_region": runner_up["Country"],
            "concentration_note": (
                f"{leader['Country']} + {runner_up['Country']} hold "
                f"{round(leader['pct_of_portfolio_severe'] + runner_up['pct_of_portfolio_severe'], 1)}% "
                f"of all severe sites"
            ),
        },
        citation=sites_citation(
            formula=(
                f"groupby(Country).mean('{metric}'); severe = {metric} >= {SEVERE_THRESHOLD} "
                "(workbook EXTREMELY-HIGH tier); share = country severe sites / portfolio severe sites"
            ),
            assumptions="Country averages are unweighted arithmetic means across that country's sites.",
        ),
    )
