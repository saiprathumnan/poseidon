"""PWI (Positive Water Impact) analytics: envelope around the worked-example engine."""

from __future__ import annotations

from analytics.base import AnalyticsResult
from engine.scoring import pwi_worked_example


def pwi_analysis() -> AnalyticsResult:
    result, citation = pwi_worked_example()
    cells = result["cells"]
    pillars = {k: v["pillar_score"] for k, v in cells.items()}
    weakest_pillar = min(pillars, key=pillars.get)
    weakest_cell = min(
        ((p, dim, cells[p][dim]) for p in cells for dim in ("availability", "accessibility", "quality")),
        key=lambda t: t[2],
    )

    cell_rows = [{"pillar": p, **v} for p, v in cells.items()]
    pollutants = result["pollutant_removed_kg_per_month"]

    return AnalyticsResult(
        intent="pwi_analysis",
        executive_metrics={
            "Site PWI Score": result["site_pwi_score"],
            "Replenishment Needed (ML/yr)": round(result["replenishment_needed_l_per_year"] / 1e6, 1),
            "Pollutant Reduction": f"{result['pct_pollutant_reduction']}%",
            "Weakest Pillar": weakest_pillar.replace("_", " "),
        },
        statistics={
            "Pillar scores": pillars,
            "Pollutants removed (kg/month)": pollutants,
            "Availability targets split": "20% site / 40% sub-basin / 40% basin of replenishment needed",
        },
        rankings=cell_rows,
        summary={
            "site_pwi_score": result["site_pwi_score"],
            "pillar_scores": pillars,
            "weakest_pillar": weakest_pillar,
            "weakest_cell": {"pillar": weakest_cell[0], "dimension": weakest_cell[1], "score": weakest_cell[2]},
            "replenishment_needed_l_per_year": result["replenishment_needed_l_per_year"],
            "pct_pollutant_reduction": result["pct_pollutant_reduction"],
            "example_site": result["inputs"]["site_name"],
        },
        visualization_data=[
            {
                "type": "cell_grid",
                "title": "PWI worked example - 3 pillars x 3 dimensions",
                "data": cell_rows,
            },
            {
                "type": "bar",
                "title": "Pollutant load removed (kg/month)",
                "data": [{"pollutant": k, "kg_per_month": v} for k, v in pollutants.items()],
                "x": "pollutant",
                "y": "kg_per_month",
            },
        ],
        recommendations_input={
            "weakest_pillar": weakest_pillar,
            "weakest_cell": f"{weakest_cell[0]} {weakest_cell[1]} ({weakest_cell[2]})",
            "improvement_lever": "raise basin-level offsets / WASH coverage to lift the weakest cells",
        },
        citation=citation,
    )
