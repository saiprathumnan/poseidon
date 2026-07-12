from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from analytics.base import AnalyticsResult
from app import llm, router
from app.schemas import AskRequest, AskResponse, Citation, VisualizationSpec
from analytics import portfolio as portfolio_analytics
from rag import retriever

app = FastAPI(title="POSEIDON API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    dispatch = router.classify_and_dispatch(req.question)

    if isinstance(dispatch, AnalyticsResult):
        narrative = llm.generate_narrative(req.question, dispatch)
        return AskResponse(
            intent=dispatch.intent,
            executive_summary=narrative.get("executive_summary", ""),
            business_insights=narrative.get("business_insights", []),
            important_statistics=dispatch.statistics,
            executive_metrics=dispatch.executive_metrics,
            supporting_evidence=[Citation(**dispatch.citation)],
            recommendations=narrative.get("recommendations", []),
            visualizations=[VisualizationSpec(**v) for v in dispatch.visualization_data],
            rankings=dispatch.rankings,
            follow_up_questions=narrative.get("follow_up_questions", []),
        )

    # Methodology / definitional question -> RAG only.
    passages, citation = retriever.retrieve(req.question)
    narrative = llm.generate_rag_narrative(req.question, passages, citation)
    return AskResponse(
        intent="rag_only",
        executive_summary=narrative.get("executive_summary", ""),
        business_insights=narrative.get("business_insights", []),
        important_statistics={},
        executive_metrics={},
        supporting_evidence=[Citation(**citation)],
        recommendations=narrative.get("recommendations", []),
        visualizations=[],
        rankings=[],
        follow_up_questions=narrative.get("follow_up_questions", []),
    )


@app.get("/portfolio")
def portfolio():
    """Cheap non-LLM endpoint the frontend can call on first load for an instant overview."""
    result = portfolio_analytics.portfolio_analysis()
    return {"summary": result.executive_metrics, "citation": result.citation}
