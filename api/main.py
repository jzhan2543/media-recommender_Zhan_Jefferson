"""FastAPI entrypoint for the Kargo Media Recommender.

Stage 0 set the endpoint signature (`POST /chat`, `ChatRequest` → `ChatResponse`).
Stream D fills the body and wires session state. Until Stream B's real graph
lands on `main`, the request path runs through a stub that pattern-matches the
brief and synthesises a representative `Recommendation` so the frontend and
Streamlit fallback can be built end-to-end.

Selection of stub vs. real graph:
  * `USE_STUB_GRAPH=1` (or any truthy value) — always use the stub.
  * Unset — try to import `src.state` and `src.graph`; if either is missing
    (true on `main`), fall back to the stub silently. This lets Stream D run
    in isolation while Stage 2 plugs in the real graph without code changes.
"""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.schemas import (
    Candidate,
    ChatRequest,
    ChatResponse,
    ClientBrief,
    Geo,
    Kpi,
    ProductBenchmark,
    Recommendation,
    Vertical,
)


def _truthy(value: str | None) -> bool:
    return value is not None and value.lower() in {"1", "true", "yes", "on"}


_FORCE_STUB = _truthy(os.environ.get("USE_STUB_GRAPH"))

_real_build_graph: Any | None = None
_real_new_state: Any | None = None
_real_append_message: Any | None = None

if not _FORCE_STUB:
    try:
        from src.graph import build_graph as _real_build_graph  # type: ignore
        from src.state import append_message as _real_append_message  # type: ignore
        from src.state import new_state as _real_new_state  # type: ignore
    except Exception:
        _real_build_graph = None
        _real_new_state = None
        _real_append_message = None


def _stub_mode_active() -> bool:
    return _FORCE_STUB or _real_build_graph is None


app = FastAPI(title="Kargo Media Recommender")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Session store
# ---------------------------------------------------------------------------

# In stub mode each session keeps a dict; in real mode the value is a
# GraphState (TypedDict). The `Any` keeps both paths typeable.
session_store: dict[str, dict[str, Any]] = {}


def _new_stub_session(session_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "messages": [],
        "brief": ClientBrief(),
        "last_recommendation": None,
    }


# ---------------------------------------------------------------------------
# Stub brief parser
# ---------------------------------------------------------------------------

_VERTICAL_PATTERNS: dict[Vertical, re.Pattern[str]] = {
    "Retail": re.compile(r"\bretail\b", re.I),
    "Finance": re.compile(r"\b(finance|bank|financial)\b", re.I),
    "Travel": re.compile(r"\btravel\b", re.I),
    "QSR": re.compile(r"\b(qsr|quick service|fast food|burger|restaurant)\b", re.I),
    "Entertainment": re.compile(r"\b(entertainment|cine|streaming|film|movie)\b", re.I),
}

_GEO_PATTERNS: dict[Geo, re.Pattern[str]] = {
    "US": re.compile(r"\b(us|u\.s\.|usa|united states|north america)\b", re.I),
    "EMEA": re.compile(r"\b(emea|europe|uk|germany|france)\b", re.I),
    "APAC": re.compile(r"\b(apac|asia|japan|singapore|australia)\b", re.I),
}

_KPI_PATTERNS: dict[Kpi, re.Pattern[str]] = {
    "ctr": re.compile(r"\b(ctr|click[- ]?through|clicks?)\b", re.I),
    "in_view_rate": re.compile(r"\b(in[- ]?view|viewability|viewable)\b", re.I),
}

_BUDGET_RE = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s?(k|m)?", re.I)
_IMPRESSION_RE = re.compile(
    r"([\d,]+(?:\.\d+)?)\s?(k|m|million|thousand)?\s+impressions", re.I
)
_ADVERTISER_RE = re.compile(
    r"^([A-Z][\w&'.-]*(?:\s+[A-Z][\w&'.-]*){0,3})\s+is\s+an?\s",
)


def _parse_budget(text: str) -> float | None:
    m = _BUDGET_RE.search(text)
    if not m:
        return None
    raw = m.group(1).replace(",", "")
    try:
        amount = float(raw)
    except ValueError:
        return None
    suffix = (m.group(2) or "").lower()
    if suffix == "k":
        amount *= 1_000
    elif suffix == "m":
        amount *= 1_000_000
    return amount


def _parse_impression_goal(text: str) -> int | None:
    m = _IMPRESSION_RE.search(text)
    if not m:
        return None
    raw = m.group(1).replace(",", "")
    try:
        amount = float(raw)
    except ValueError:
        return None
    suffix = (m.group(2) or "").lower()
    if suffix in {"k", "thousand"}:
        amount *= 1_000
    elif suffix in {"m", "million"}:
        amount *= 1_000_000
    return int(amount)


def _parse_advertiser(text: str) -> str | None:
    m = _ADVERTISER_RE.search(text.strip())
    if m:
        return m.group(1).strip()
    return None


def _pick_unique(patterns: dict[Any, re.Pattern[str]], text: str) -> Any:
    """Return the single matching key, or None if zero or multiple match.

    The "multiple match → none" rule guards against briefs like
    "have not said whether they care more about CTR or in-view rate", where
    both KPI patterns hit and the right behavior is to ask a follow-up.
    """
    hits = [k for k, p in patterns.items() if p.search(text)]
    return hits[0] if len(hits) == 1 else None


def _merge_brief(existing: ClientBrief, text: str) -> ClientBrief:
    """Re-parse `text` and only overwrite fields that are still unset."""
    updates: dict[str, Any] = {}

    if existing.advertiser is None:
        advertiser = _parse_advertiser(text)
        if advertiser:
            updates["advertiser"] = advertiser

    if existing.vertical is None:
        vertical = _pick_unique(_VERTICAL_PATTERNS, text)
        if vertical:
            updates["vertical"] = vertical

    if existing.geo is None:
        geo = _pick_unique(_GEO_PATTERNS, text)
        if geo:
            updates["geo"] = geo

    if existing.primary_kpi is None:
        kpi = _pick_unique(_KPI_PATTERNS, text)
        if kpi:
            updates["primary_kpi"] = kpi

    if existing.budget_usd is None:
        budget = _parse_budget(text)
        if budget is not None:
            updates["budget_usd"] = budget

    if existing.impression_goal is None:
        goal = _parse_impression_goal(text)
        if goal is not None:
            updates["impression_goal"] = goal

    if not updates:
        return existing
    return existing.model_copy(update=updates)


# ---------------------------------------------------------------------------
# Stub recommendation builder
# ---------------------------------------------------------------------------

# Hand-tuned numbers — representative, not real. Replaced by Stream A/B output
# in Stage 2.
_STUB_PRODUCTS: list[dict[str, Any]] = [
    {"product_id": "P001", "product_name": "Display Plus",     "cpm": 12.00, "ctr": 0.0048, "in_view_rate": 0.71, "available_imps": 4_500_000, "inventory_risk": 0.88, "pool": 18_000_000},
    {"product_id": "P002", "product_name": "Video Spotlight",  "cpm": 18.00, "ctr": 0.0061, "in_view_rate": 0.83, "available_imps": 2_900_000, "inventory_risk": 0.91, "pool": 12_500_000},
    {"product_id": "P003", "product_name": "Commerce Connect", "cpm": 15.00, "ctr": 0.0094, "in_view_rate": 0.69, "available_imps": 3_400_000, "inventory_risk": 0.84, "pool": 14_000_000},
    {"product_id": "P004", "product_name": "Social Amplifier", "cpm":  9.00, "ctr": 0.0052, "in_view_rate": 0.66, "available_imps": 5_800_000, "inventory_risk": 0.79, "pool": 20_000_000},
    {"product_id": "P005", "product_name": "Premium Takeover", "cpm": 32.00, "ctr": 0.0072, "in_view_rate": 0.88, "available_imps": 1_200_000, "inventory_risk": 0.92, "pool": 6_500_000},
    {"product_id": "P006", "product_name": "Attention Builder","cpm": 14.00, "ctr": 0.0058, "in_view_rate": 0.78, "available_imps": 3_100_000, "inventory_risk": 0.86, "pool": 13_500_000},
]


def _stub_candidate(spec: dict[str, Any], brief: ClientBrief, required_imps: int) -> Candidate:
    estimated = int((brief.budget_usd or 0.0) / spec["cpm"] * 1000)
    risk_adjusted = int(min(estimated, spec["available_imps"]) * spec["inventory_risk"])
    viable = risk_adjusted >= required_imps
    benchmark = ProductBenchmark(
        product_id=spec["product_id"],
        ctr=spec["ctr"],
        in_view_rate=spec["in_view_rate"],
        total_impressions_pool=spec["pool"],
    )
    return Candidate(
        product_id=spec["product_id"],
        product_name=spec["product_name"],
        cpm=spec["cpm"],
        benchmark=benchmark,
        estimated_impressions=estimated,
        available_imps=spec["available_imps"],
        inventory_risk=spec["inventory_risk"],
        risk_adjusted_imps=risk_adjusted,
        required_imps=required_imps,
        viable=viable,
        rejection_reason=None,
    )


def _stub_recommendation(brief: ClientBrief) -> Recommendation:
    assert brief.is_complete(), "stub recommendation requires a complete brief"
    kpi: Kpi = brief.primary_kpi  # type: ignore[assignment]
    required_imps = brief.impression_goal or 0

    candidates = [_stub_candidate(spec, brief, required_imps) for spec in _STUB_PRODUCTS]
    candidates.sort(key=lambda c: c.benchmark.ctr if kpi == "ctr" else c.benchmark.in_view_rate, reverse=True)

    flags: list[str] = []
    selected: list[Candidate] = []
    rejected: list[Candidate] = []

    viable = [c for c in candidates if c.viable]
    if viable:
        top = viable[0]
        selected = [top]
        rejected = [
            c.model_copy(update={"rejection_reason": _rejection_reason(c, top, kpi)})
            for c in candidates
            if c.product_id != top.product_id
        ][:3]
        if top.inventory_risk < 0.80:
            flags.append("low_inventory_confidence")
    else:
        bundle: list[Candidate] = []
        cumulative = 0
        for c in candidates:
            bundle.append(c)
            cumulative += c.risk_adjusted_imps
            if cumulative >= required_imps or len(bundle) == 3:
                break
        selected = bundle
        flags.append("bundled_for_scale")
        if any(c.inventory_risk < 0.80 for c in bundle):
            flags.append("low_inventory_confidence")
        rejected = [
            c.model_copy(update={"rejection_reason": "Did not clear scale on its own"})
            for c in candidates
            if c.product_id not in {b.product_id for b in bundle}
        ][:3]

    rationale = _stub_rationale(brief, selected, flags)
    return Recommendation(
        interpreted_brief=brief,
        selected=selected,
        rejected=rejected,
        rationale=rationale,
        flags=flags,
    )


def _rejection_reason(candidate: Candidate, winner: Candidate, kpi: Kpi) -> str:
    metric = candidate.benchmark.ctr if kpi == "ctr" else candidate.benchmark.in_view_rate
    winner_metric = winner.benchmark.ctr if kpi == "ctr" else winner.benchmark.in_view_rate
    label = "CTR" if kpi == "ctr" else "in-view rate"
    if not candidate.viable:
        return f"Did not clear required impressions after risk adjustment ({candidate.risk_adjusted_imps:,} vs {candidate.required_imps:,})."
    return f"Lower {label} than {winner.product_name} ({metric:.2%} vs {winner_metric:.2%})."


def _stub_rationale(brief: ClientBrief, selected: list[Candidate], flags: list[str]) -> str:
    if not selected:
        return "No viable plan could be assembled from the available inventory."
    kpi = "click-through rate" if brief.primary_kpi == "ctr" else "in-view rate"
    geo = brief.geo or "the target market"
    vertical = brief.vertical or "this vertical"
    if len(selected) == 1:
        top = selected[0]
        body = (
            f"For a {vertical} advertiser targeting {geo} with a ${(brief.budget_usd or 0):,.0f} budget, "
            f"{top.product_name} is the strongest single placement on {kpi}. "
            f"Estimated {top.estimated_impressions:,} impressions (risk-adjusted {top.risk_adjusted_imps:,}) "
            f"clears the {top.required_imps:,} required."
        )
        if "low_inventory_confidence" in flags:
            body += " Inventory confidence is below 0.80, so monitor pacing in the first week."
        return body
    names = ", ".join(c.product_name for c in selected)
    total = sum(c.risk_adjusted_imps for c in selected)
    return (
        f"No single product cleared the required {selected[0].required_imps:,} impressions on its own, "
        f"so a bundle of {names} was assembled to deliver ~{total:,} risk-adjusted impressions while "
        f"keeping {kpi} as the ranking signal."
    )


# ---------------------------------------------------------------------------
# Follow-up questions
# ---------------------------------------------------------------------------

_FOLLOWUPS: dict[str, str] = {
    "vertical": "Which vertical does this campaign sit in? Pick from Retail, Finance, Travel, QSR, or Entertainment.",
    "primary_kpi": "Which KPI matters most — click-through rate (CTR) or in-view rate?",
    "geo": "Which geo are we targeting — US, EMEA, or APAC?",
    "budget_usd": "What's the campaign budget in USD?",
}


def _ask_followup(missing: list[str]) -> str:
    for field in ("vertical", "primary_kpi", "geo", "budget_usd"):
        if field in missing:
            return _FOLLOWUPS[field]
    return "Could you share a bit more about the campaign?"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "stub" if _stub_mode_active() else "graph"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or uuid.uuid4().hex
    if _stub_mode_active():
        return _chat_stub(session_id, request.message)
    return _chat_graph(session_id, request.message)


def _chat_stub(session_id: str, message: str) -> ChatResponse:
    session = session_store.get(session_id)
    if session is None or "brief" not in session:
        session = _new_stub_session(session_id)
        session_store[session_id] = session

    session["messages"].append({"role": "user", "content": message})

    brief: ClientBrief = session["brief"]
    brief = _merge_brief(brief, message)
    session["brief"] = brief

    if not brief.is_complete():
        followup = _ask_followup(brief.missing_required())
        session["messages"].append({"role": "assistant", "content": followup})
        return ChatResponse(session_id=session_id, content=followup, recommendation=None)

    recommendation = _stub_recommendation(brief)
    session["last_recommendation"] = recommendation
    summary = _summary_message(recommendation)
    session["messages"].append({"role": "assistant", "content": summary})
    return ChatResponse(
        session_id=session_id,
        content=summary,
        recommendation=recommendation,
    )


def _summary_message(rec: Recommendation) -> str:
    if not rec.selected:
        return "I couldn't find a viable plan from the available inventory."
    if len(rec.selected) == 1:
        top = rec.selected[0]
        return (
            f"Top pick: {top.product_name} at ${top.cpm:.0f} CPM, "
            f"projected {top.risk_adjusted_imps:,} risk-adjusted impressions."
        )
    names = ", ".join(c.product_name for c in rec.selected)
    total = sum(c.risk_adjusted_imps for c in rec.selected)
    return f"Bundle: {names} — combined {total:,} risk-adjusted impressions to clear scale."


def _chat_graph(session_id: str, message: str) -> ChatResponse:
    """Real-graph path. Only reachable once Stream B's state/graph land."""
    assert _real_build_graph is not None
    assert _real_new_state is not None
    assert _real_append_message is not None

    state = session_store.get(session_id)
    if state is None:
        state = _real_new_state(session_id)
        session_store[session_id] = state

    _real_append_message(state, role="user", content=message)
    final_state = _real_build_graph().invoke(state)
    session_store[session_id] = final_state

    messages = final_state.get("messages", [])
    last = messages[-1] if messages else {"content": ""}
    return ChatResponse(
        session_id=session_id,
        content=last.get("content", ""),
        recommendation=final_state.get("recommendation"),
    )
