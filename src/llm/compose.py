"""Compose 3–5 sentences of rationale prose for a structured Recommendation.

Takes a Recommendation (rationale typically empty), returns the rationale text.
The deterministic engine has already chosen the products and computed every
metric; this call only paraphrases the structured pick into a paragraph a
strategist can paste into a deck or client email. See prompts/compose.md for
the contract.
"""

from __future__ import annotations

import os

from src.schemas import Candidate, Recommendation

from ._shared import get_client, load_prompt

MODEL = os.environ.get("CLAUDE_COMPOSE_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 512


def _format_candidate(c: Candidate, label: str) -> str:
    lines = [
        f"  [{label}] {c.product_id} {c.product_name} — CPM ${c.cpm:.2f}",
        f"      benchmark: CTR {c.benchmark.ctr * 100:.2f}%, "
        f"in-view {c.benchmark.in_view_rate * 100:.2f}% "
        f"(pooled over {c.benchmark.total_impressions_pool:,} impressions)",
        f"      inventory: {c.available_imps:,} available × risk {c.inventory_risk:.2f} "
        f"= {c.risk_adjusted_imps:,} risk-adjusted",
        f"      need: {c.required_imps:,} required, "
        f"{c.estimated_impressions:,} estimated from budget",
        f"      viable: {c.viable}",
    ]
    if c.rejection_reason:
        lines.append(f"      rejection_reason: {c.rejection_reason}")
    return "\n".join(lines)


def _format_recommendation(rec: Recommendation) -> str:
    brief = rec.interpreted_brief
    parts = [
        "BRIEF",
        f"  advertiser: {brief.advertiser}",
        f"  vertical: {brief.vertical}",
        f"  primary_kpi: {brief.primary_kpi}",
        f"  geo: {brief.geo}",
        f"  budget_usd: {brief.budget_usd}",
        f"  impression_goal: {brief.impression_goal}",
        "",
        f"SELECTED ({len(rec.selected)} product{'s' if len(rec.selected) != 1 else ''})",
    ]
    for c in rec.selected:
        parts.append(_format_candidate(c, "SELECTED"))

    if rec.rejected:
        parts.append("")
        parts.append(f"REJECTED (top {len(rec.rejected)} alternative"
                     f"{'s' if len(rec.rejected) != 1 else ''})")
        for c in rec.rejected:
            parts.append(_format_candidate(c, "REJECTED"))

    parts.append("")
    parts.append(f"FLAGS: {rec.flags if rec.flags else '(none)'}")
    return "\n".join(parts)


def compose(rec: Recommendation) -> str:
    """Generate 3–5 sentences of rationale prose for the recommendation.

    Does not mutate `rec`. Caller is responsible for assigning the returned
    string back onto rec.rationale if persistence is needed.
    """
    if not rec.selected:
        raise ValueError("compose called with no selected candidates")

    client = get_client()
    system_prompt = load_prompt("compose")
    user_msg = _format_recommendation(rec)

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_msg}],
    )

    for block in response.content:
        if block.type == "text":
            return block.text.strip()

    raise RuntimeError(
        f"Claude returned no text content; got: {[b.type for b in response.content]}"
    )
