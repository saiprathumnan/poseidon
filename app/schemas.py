from typing import Any, Optional

from pydantic import BaseModel


class VisualizationSpec(BaseModel):
    """Chart spec computed by the analytics layer; the frontend renders it verbatim.

    type: bar | grouped_bar | pie | treemap | choropleth | line | table | cell_grid
    """

    type: str
    title: str
    data: list[dict[str, Any]]
    x: Optional[str] = None
    y: Optional[str] = None
    color: Optional[str] = None
    names: Optional[str] = None        # pie: label column
    values: Optional[str] = None       # pie / treemap / choropleth: value column
    path: Optional[list[str]] = None   # treemap: hierarchy columns
    locations: Optional[str] = None    # choropleth: country-name column


class Citation(BaseModel):
    source: str
    formula: str
    assumptions: str
    confidence: str
    timestamp: str


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    """Business-first answer envelope.

    Sections 1-7 in render order: executive summary, business insights,
    important statistics, evidence, recommendations, visualizations
    (charts + rankings table + KPI metrics), follow-up questions.
    Only executive_summary / business_insights / recommendations /
    follow_up_questions are LLM-written; every number elsewhere comes
    straight from the analytics layer.
    """

    intent: str
    executive_summary: str
    business_insights: list[str]
    important_statistics: dict[str, Any]
    executive_metrics: dict[str, Any]
    supporting_evidence: list[Citation]
    recommendations: list[str]
    visualizations: list[VisualizationSpec]
    rankings: list[dict[str, Any]]
    follow_up_questions: list[str]
