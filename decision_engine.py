"""
decision_engine.py
-------------------
Phase 1 of the Decision Intelligence redesign: the Analytics Engine.

Pure pandas computation over the enterprise site portfolio. Never generates
natural language and never calls an LLM -- it only returns structured
business metrics that the Knowledge Engine (Ollama) or, later, the
Prediction Engine (Gemini) can narrate or reason over. Every number here is
directly traceable to the ingested CSV that produced it.
"""

import pandas as pd

from intelligence import _find_site_table, _numeric_risk_columns


def _overall_risk_col(df) -> str | None:
    dims = _numeric_risk_columns(df)
    return next((c for c in dims if "overal" in c.lower()), dims[0] if dims else None)


def compute_enterprise_analytics(countries: list[str] | None = None) -> dict | None:
    """Structured portfolio metrics: no prose, no LLM. Returns None if no
    enterprise dataset has been ingested yet."""
    site = _find_site_table()
    if site is None:
        return None
    df, path, country_col = site

    risk_col = _overall_risk_col(df)
    if risk_col is None:
        return None

    risks = pd.to_numeric(df[risk_col], errors="coerce")
    by_country = (
        df.assign(_risk=risks)
        .dropna(subset=["_risk"])
        .groupby(country_col)["_risk"]
        .mean()
        .sort_values(ascending=False)
    )

    dist_series = risks.dropna().round().astype(int).value_counts().sort_index()
    risk_distribution = {f"risk_{k}": int(v) for k, v in dist_series.items()}

    result = {
        "source": path,
        "total_sites": int(len(df)),
        "countries_covered": int(df[country_col].nunique()),
        "highest_country": str(by_country.index[0]) if len(by_country) else None,
        "highest_country_avg_risk": round(float(by_country.iloc[0]), 2) if len(by_country) else None,
        "average_risk": round(float(risks.mean()), 2) if risks.notna().any() else None,
        "high_risk_sites": int((risks >= 4).sum()),
        "risk_distribution": risk_distribution,
        # No repeated-observation time axis exists in this dataset today, so
        # trend is honestly empty rather than fabricated.
        "trend": {},
        "recommendation_input": {
            "high_risk_share": round(float((risks >= 4).mean()), 3) if risks.notna().any() else None,
            "worst_countries": [
                {"country": str(c), "avg_risk": round(float(v), 2)}
                for c, v in by_country.head(5).items()
            ],
        },
    }

    if countries:
        wanted = {c.lower() for c in countries}
        result["requested_countries"] = [
            {
                "country": str(c),
                "avg_risk": round(float(v), 2),
                "sites": int((df[country_col].astype(str).str.lower() == c.lower()).sum()),
            }
            for c, v in by_country.items()
            if str(c).lower() in wanted
        ]

    return result
