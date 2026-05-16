"""Parse a free-text client brief into a structured ClientBrief.

Uses Anthropic tool-use with forced tool_choice so the model must emit a
`record_brief` call. The system prompt (which embeds the product catalog) is
sent as a single `cache_control: ephemeral` block — see prompts/parse_brief.md
for the prompt text and rationale.

Tool-schema shape: each slot is independently optional. The model is told to
omit unknown slots rather than guess; pydantic defaults absent slots to None
on construction. Enum spelling is enforced both in the tool schema and by
pydantic at ClientBrief() time, so a malformed enum raises ValidationError
rather than silently coercing.
"""

from __future__ import annotations

import os
from typing import Any

from src.schemas import ClientBrief

from ._shared import get_client, load_prompt

MODEL = os.environ.get("CLAUDE_PARSE_MODEL", "claude-sonnet-4-6")
MAX_TOKENS = 1024

RECORD_BRIEF_TOOL: dict[str, Any] = {
    "name": "record_brief",
    "description": (
        "Record the structured client brief extracted from the strategist's "
        "free-text message. Omit any slot the brief does not explicitly state — "
        "do not guess. Map synonyms to the listed enum values before recording."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "advertiser": {
                "type": "string",
                "description": (
                    "Brand or company name as stated in the brief. Omit if the "
                    "brief uses a generic descriptor like 'a new mobile app' or "
                    "'a Finance brand' instead of naming a specific advertiser."
                ),
            },
            "vertical": {
                "type": "string",
                "enum": ["Retail", "Finance", "Travel", "QSR", "Entertainment"],
                "description": "Advertiser vertical. Omit if not stated.",
            },
            "primary_kpi": {
                "type": "string",
                "enum": ["ctr", "in_view_rate"],
                "description": (
                    "Primary KPI. Map 'CTR' / 'click-through rate' / 'clicks' "
                    "to 'ctr'; map 'in-view' / 'viewability' / 'viewable rate' "
                    "to 'in_view_rate'. Omit if not stated."
                ),
            },
            "geo": {
                "type": "string",
                "enum": ["US", "EMEA", "APAC"],
                "description": "Target geo. Omit if not stated.",
            },
            "budget_usd": {
                "type": "number",
                "description": (
                    "Total campaign budget in USD as a number (no symbol, no "
                    "commas). Convert '30k' / '$30,000' / 'thirty thousand' to "
                    "30000. Omit if not stated."
                ),
            },
            "impression_goal": {
                "type": "integer",
                "description": (
                    "Minimum impression floor as an integer, only when explicitly "
                    "stated ('at least 800,000 impressions' → 800000). Omit "
                    "otherwise; do not infer a floor from the budget."
                ),
            },
        },
        "required": [],
        "additionalProperties": False,
    },
}


def parse_brief(text: str) -> ClientBrief:
    """Extract a ClientBrief from a free-text client brief.

    Forces a single record_brief tool call and constructs the ClientBrief
    from the tool's input dict. Raises if the model fails to call the tool
    or returns an enum value pydantic rejects.
    """
    client = get_client()
    system_prompt = load_prompt("parse_brief")

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=[
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        tools=[RECORD_BRIEF_TOOL],
        tool_choice={"type": "tool", "name": "record_brief"},
        messages=[{"role": "user", "content": text}],
    )

    tool_input: dict[str, Any] | None = None
    for block in response.content:
        if block.type == "tool_use" and block.name == "record_brief":
            tool_input = dict(block.input)
            break

    if tool_input is None:
        raise RuntimeError(
            "Claude did not call record_brief; got content blocks: "
            f"{[b.type for b in response.content]}"
        )

    return ClientBrief(**tool_input)
