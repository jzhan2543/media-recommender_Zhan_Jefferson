"""Stage 0 contracts. Read-only after commit.

These pydantic models are the single source of truth for the shapes that flow
between LangGraph nodes, the LLM tool-use schemas, and the FastAPI response.
Downstream streams MUST NOT change these signatures — if a contract needs to
change, raise it and re-run Stage 0.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Vertical = Literal["Retail", "Finance", "Travel", "QSR", "Entertainment"]
Geo = Literal["US", "EMEA", "APAC"]
Kpi = Literal["ctr", "in_view_rate"]

REQUIRED_BRIEF_FIELDS: tuple[str, ...] = ("vertical", "primary_kpi", "geo", "budget_usd")


class ClientBrief(BaseModel):
    """Structured view of a media-strategist brief.

    `advertiser` and `impression_goal` are optional. Everything in
    REQUIRED_BRIEF_FIELDS is required before the graph can produce a
    recommendation.
    """

    advertiser: str | None = None
    vertical: Vertical | None = None
    primary_kpi: Kpi | None = None
    geo: Geo | None = None
    budget_usd: float | None = None
    impression_goal: int | None = None

    def missing_required(self) -> list[str]:
        return [field for field in REQUIRED_BRIEF_FIELDS if getattr(self, field) is None]

    def is_complete(self) -> bool:
        return not self.missing_required()


class ProductBenchmark(BaseModel):
    """Pooled performance benchmark for a (product, vertical) cell.

    Volume-weighted: pool all line items for the cell, then divide pooled
    metrics by pooled impressions.
    """

    product_id: str
    ctr: float
    in_view_rate: float
    total_impressions_pool: int


class Candidate(BaseModel):
    """A product evaluated against the brief.

    `risk_adjusted_imps = int(available_imps * inventory_risk)`.
    `viable` iff `risk_adjusted_imps >= required_imps`.
    """

    product_id: str
    product_name: str
    cpm: float
    benchmark: ProductBenchmark
    estimated_impressions: int
    available_imps: int
    inventory_risk: float
    risk_adjusted_imps: int
    required_imps: int
    viable: bool
    rejection_reason: str | None = None


class Recommendation(BaseModel):
    """The structured payload the UI renders.

    `selected` is a single candidate by default; up to 3 when a bundle was
    needed to clear scale. `rejected` carries the top-N alternatives with
    rejection_reason populated.
    """

    interpreted_brief: ClientBrief
    selected: list[Candidate] = Field(default_factory=list)
    rejected: list[Candidate] = Field(default_factory=list)
    rationale: str = ""
    flags: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    role: Literal["assistant"] = "assistant"
    content: str
    recommendation: Recommendation | None = None
