"""LangGraph orchestration for the media-recommendation flow.

Node graph:

    START → parse_brief → needs_clarification?
                            ├─ "ask_followup"      → ask_followup → END
                            └─ "compute_benchmarks" → compute_benchmarks
                                                    → estimate_impressions
                                                    → check_inventory
                                                    → rank_and_bundle
                                                    → compose_rationale → END

ask_followup HALTs (END). The next user turn re-enters at parse_brief, and the
non-destructive `merge_brief` in state.py preserves the fields we already
parsed from earlier turns.

LLM functions are imported inside node bodies. Stream C may not have written
those modules yet; lazy import means importing src.graph never crashes, and
mock.patch("src.llm.<mod>.<fn>", ...) still resolves at call time.

Tool functions are accessed through `tools_mod.<fn>` so the same patch pattern
(`mock.patch("src.tools.<fn>", ...)`) works even though `src.tools` is imported
at module load time.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal

from langgraph.graph import END, START, StateGraph

import src.tools as tools_mod
from src.schemas import Candidate, ClientBrief, Recommendation
from src.state import GraphState, latest_user_message, merge_brief

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_catalog() -> list[dict]:
    """Read product_catalog.csv into a list of {product_id, product_name, cpm}.

    Kept local so Stream B doesn't couple to Stream A's data_loader module
    (which may still be a stub). Patchable in tests for fixture catalogs.
    """
    csv_path = _PROJECT_ROOT / "product_catalog.csv"
    if not csv_path.exists():
        return []
    with csv_path.open() as f:
        return [
            {
                "product_id": row["product_id"],
                "product_name": row["product_name"],
                "cpm": float(row["cpm"]),
            }
            for row in csv.DictReader(f)
        ]


def _brief_required_imps(brief: ClientBrief, candidates: list[Candidate]) -> int:
    """Brief-level required impressions for the bundling decision in rank_and_select.

    Policy: brief.impression_goal if set, else int(budget / median_cpm * 1000).
    Per-candidate required_imps (used for individual viability) lives on each
    Candidate; this number is only the cumulative target the bundle must clear.
    """
    if brief.impression_goal:
        return int(brief.impression_goal)
    if not candidates or brief.budget_usd is None:
        return 0
    cpms = sorted(c.cpm for c in candidates)
    median_cpm = cpms[len(cpms) // 2]
    if median_cpm <= 0:
        return 0
    return int(brief.budget_usd / median_cpm * 1000)


def parse_brief_node(state: GraphState) -> dict:
    """Parse the latest user message and merge into state['brief']."""
    from src.llm.parse_brief import parse_brief

    text = latest_user_message(state) or ""
    incoming = parse_brief(text)
    merged = merge_brief(state.get("brief") or ClientBrief(), incoming)
    return {"brief": merged, "awaiting_user": False}


def needs_clarification(state: GraphState) -> Literal["ask_followup", "compute_benchmarks"]:
    """Conditional edge: route to ask_followup if any required field is None."""
    brief: ClientBrief = state.get("brief") or ClientBrief()
    return "ask_followup" if brief.missing_required() else "compute_benchmarks"


def ask_followup_node(state: GraphState) -> dict:
    """Append a clarification question and halt awaiting the user's reply."""
    from src.llm.ask_followup import ask_followup

    brief: ClientBrief = state.get("brief") or ClientBrief()
    question = ask_followup(brief.missing_required())
    return {
        "messages": [{"role": "assistant", "content": question}],
        "awaiting_user": True,
    }


def compute_benchmarks_node(state: GraphState) -> dict:
    """Build one partial Candidate per catalog product with benchmarks filled."""
    brief: ClientBrief = state["brief"]
    candidates: list[Candidate] = []
    for product in _load_catalog():
        bench = tools_mod.compute_benchmark(product["product_id"], brief.vertical)
        candidates.append(
            Candidate(
                product_id=product["product_id"],
                product_name=product["product_name"],
                cpm=product["cpm"],
                benchmark=bench,
                estimated_impressions=0,
                available_imps=0,
                inventory_risk=0.0,
                risk_adjusted_imps=0,
                required_imps=0,
                viable=False,
            )
        )
    return {"candidates": candidates}


def estimate_impressions_node(state: GraphState) -> dict:
    """Fill estimated_impressions and per-candidate required_imps."""
    brief: ClientBrief = state["brief"]
    updated: list[Candidate] = []
    for cand in state["candidates"]:
        est = tools_mod.estimate_impressions(brief.budget_usd or 0.0, cand.cpm)
        required = int(brief.impression_goal) if brief.impression_goal else est
        updated.append(
            cand.model_copy(update={"estimated_impressions": est, "required_imps": required})
        )
    return {"candidates": updated}


def check_inventory_node(state: GraphState) -> dict:
    """Populate available_imps and inventory_risk per candidate.

    risk_adjusted_imps and viable are left for rank_and_select per Stream A's
    contract (single source of truth for viability math).
    """
    brief: ClientBrief = state["brief"]
    updated: list[Candidate] = []
    for cand in state["candidates"]:
        avail, risk = tools_mod.check_inventory(cand.product_id, brief.vertical, brief.geo)
        updated.append(
            cand.model_copy(update={"available_imps": avail, "inventory_risk": risk})
        )
    return {"candidates": updated}


def rank_and_bundle_node(state: GraphState) -> dict:
    """Pick single best (or bundle ≤3) and surface flags."""
    brief: ClientBrief = state["brief"]
    candidates = state["candidates"]
    required = _brief_required_imps(brief, candidates)
    selected, rejected = tools_mod.rank_and_select(candidates, brief.primary_kpi, required)

    flags: list[str] = []
    if len(selected) > 1:
        flags.append("bundled_for_scale")
    if any(c.inventory_risk < 0.80 for c in selected):
        flags.append("low_inventory_confidence")

    rec_without_rationale = Recommendation(
        interpreted_brief=brief,
        selected=selected,
        rejected=rejected,
        rationale="",
        flags=flags,
    )
    return {
        "candidates": selected + rejected,
        "flags": flags,
        "recommendation": rec_without_rationale,
    }


def compose_rationale_node(state: GraphState) -> dict:
    """Generate rationale prose and finalize the recommendation."""
    from src.llm.compose import compose

    rec: Recommendation = state["recommendation"]
    rationale = compose(rec)
    final_rec = rec.model_copy(update={"rationale": rationale})
    return {
        "recommendation": final_rec,
        "messages": [{"role": "assistant", "content": rationale}],
    }


def build_graph():
    """Compile and return the StateGraph.

    The compiled graph accepts a starting GraphState and runs to either
    END-via-ask_followup (awaiting more user input) or END-via-compose_rationale
    (recommendation ready).
    """
    g = StateGraph(GraphState)
    g.add_node("parse_brief", parse_brief_node)
    g.add_node("ask_followup", ask_followup_node)
    g.add_node("compute_benchmarks", compute_benchmarks_node)
    g.add_node("estimate_impressions", estimate_impressions_node)
    g.add_node("check_inventory", check_inventory_node)
    g.add_node("rank_and_bundle", rank_and_bundle_node)
    g.add_node("compose_rationale", compose_rationale_node)

    g.add_edge(START, "parse_brief")
    g.add_conditional_edges(
        "parse_brief",
        needs_clarification,
        {
            "ask_followup": "ask_followup",
            "compute_benchmarks": "compute_benchmarks",
        },
    )
    g.add_edge("ask_followup", END)
    g.add_edge("compute_benchmarks", "estimate_impressions")
    g.add_edge("estimate_impressions", "check_inventory")
    g.add_edge("check_inventory", "rank_and_bundle")
    g.add_edge("rank_and_bundle", "compose_rationale")
    g.add_edge("compose_rationale", END)

    return g.compile()
