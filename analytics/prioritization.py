"""Investment prioritization and off-track analysis on top of the weighted ranking engine."""

from __future__ import annotations

from typing import Optional

from analytics.base import (
    SEVERE_THRESHOLD,
    AnalyticsResult,
    dist_stats,
    load_sites,
    pct,
    sites_citation,
)
from engine.scoring import DEFAULT_WEIGHTS, rank_sites


def investment_priorities(top_n: int = 10, country: Optional[str] = None) -> AnalyticsResult:
    ranked, engine_citation = rank_sites(top_n=top_n, country=country)
    df = load_sites()
    scope = df[df["Country"].str.lower() == country.lower()] if country else df

    country_mix = ranked["Country"].value_counts().to_dict()
    industry_mix = ranked["industry"].value_counts().to_dict()
    extreme_in_top = int((ranked["Overall Risk"] >= SEVERE_THRESHOLD).sum())
    portfolio_extreme = int((scope["Overall Risk"] >= SEVERE_THRESHOLD).sum())

    rankings = ranked.round({"priority_score": 3}).to_dict("records")

    return AnalyticsResult(
        intent="investment_priorities" + (f":{country}" if country else ""),
        executive_metrics={
            "Sites Shortlisted": len(rankings),
            "No.1 Priority Site": rankings[0]["Site ID"] if rankings else "n/a",
            "Extreme-Risk Sites in Shortlist": extreme_in_top,
            "Top Country in Shortlist": max(country_mix, key=country_mix.get) if country_mix else "n/a",
            "Top Industry in Shortlist": max(industry_mix, key=industry_mix.get) if industry_mix else "n/a",
        },
        statistics={
            "Priority score distribution (shortlist)": dist_stats(ranked["priority_score"]),
            "Shortlist country mix": country_mix,
            "Shortlist industry mix": industry_mix,
            "Scope": f"{len(scope)} sites" + (f" in {country}" if country else " portfolio-wide"),
            f"Extreme-risk sites in scope (Overall Risk >= {SEVERE_THRESHOLD})": portfolio_extreme,
        },
        rankings=rankings,
        summary={
            "top_site": rankings[0] if rankings else None,
            "shortlist_size": len(rankings),
            "country_mix": country_mix,
            "industry_mix": industry_mix,
            "extreme_in_shortlist": extreme_in_top,
            "weights_used": DEFAULT_WEIGHTS,
        },
        visualization_data=[
            {
                "type": "bar",
                "title": f"Top {len(rankings)} investment priorities (weighted score)",
                "data": rankings,
                "x": "Site ID",
                "y": "priority_score",
                "color": "Country",
            },
            {
                "type": "pie",
                "title": "Shortlist country mix",
                "data": [{"Country": k, "sites": v} for k, v in country_mix.items()],
                "names": "Country",
                "values": "sites",
            },
        ],
        recommendations_input={
            "first_move": rankings[0]["Site ID"] if rankings else None,
            "cluster_region": max(country_mix, key=country_mix.get) if country_mix else None,
            "cluster_industry": max(industry_mix, key=industry_mix.get) if industry_mix else None,
            "weights_are_adjustable": True,
        },
        citation=engine_citation,
    )


def off_track_analysis(top_n: int = 15) -> AnalyticsResult:
    ranked, engine_citation = rank_sites(top_n=top_n)
    flagged = ranked[ranked["risk_tier"].isin(["EXTREMELY HIGH", "HIGH"])]
    df = load_sites()
    portfolio_flagged = df[df["Overall Risk"] >= 3]

    by_country = portfolio_flagged.groupby("Country").size().sort_values(ascending=False)
    by_industry = portfolio_flagged.groupby("industry").size().sort_values(ascending=False)
    rankings = flagged.round({"priority_score": 3}).to_dict("records")

    return AnalyticsResult(
        intent="off_track_sites",
        executive_metrics={
            "Sites Flagged HIGH+ Portfolio-wide": int(len(portfolio_flagged)),
            "Share of Portfolio": f"{pct(len(portfolio_flagged), len(df))}%",
            "Worst-Exposed Country": by_country.index[0] if len(by_country) else "n/a",
            "Worst-Exposed Industry": by_industry.index[0] if len(by_industry) else "n/a",
        },
        statistics={
            "Flagged sites by country (top 5)": by_country.head(5).astype(int).to_dict(),
            "Flagged sites by industry": by_industry.astype(int).to_dict(),
            "Overall Risk distribution (flagged)": dist_stats(portfolio_flagged["Overall Risk"]),
        },
        rankings=rankings,
        summary={
            "flagged_total": int(len(portfolio_flagged)),
            "flagged_share_pct": pct(len(portfolio_flagged), len(df)),
            "worst_country": by_country.index[0] if len(by_country) else None,
            "worst_country_count": int(by_country.iloc[0]) if len(by_country) else 0,
            "worst_industry": by_industry.index[0] if len(by_industry) else None,
            "priority_examples": rankings[:5],
        },
        visualization_data=[
            {
                "type": "bar",
                "title": "HIGH+ risk sites by country",
                "data": [{"Country": k, "sites": int(v)} for k, v in by_country.items()],
                "x": "Country",
                "y": "sites",
            },
            {
                "type": "table",
                "title": "Highest-priority flagged sites",
                "data": rankings,
            },
        ],
        recommendations_input={
            "epicenter_country": by_country.index[0] if len(by_country) else None,
            "epicenter_industry": by_industry.index[0] if len(by_industry) else None,
            "flagged_share_pct": pct(len(portfolio_flagged), len(df)),
        },
        citation=engine_citation,
    )
