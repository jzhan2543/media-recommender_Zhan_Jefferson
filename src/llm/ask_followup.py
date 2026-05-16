"""Generate one short polite clarifying question for missing brief slots.

Cheap, low-latency Haiku call. Takes the list of missing slot field names
(matches src/schemas.py:REQUIRED_BRIEF_FIELDS) and returns a single
sentence the chatbot can render verbatim. See prompts/ask_followup.md for
the exact contract.
"""

from __future__ import annotations

import os

from ._shared import get_client, load_prompt

MODEL = os.environ.get("CLAUDE_FOLLOWUP_MODEL", "claude-haiku-4-5-20251001")
MAX_TOKENS = 256


def ask_followup(missing: list[str]) -> str:
    """Return one short polite question covering the missing required slots.

    `missing` must be a non-empty list of field names drawn from
    REQUIRED_BRIEF_FIELDS: vertical, primary_kpi, geo, budget_usd.

    The returned string has no surrounding quotes, no preface, no markdown.
    """
    if not missing:
        raise ValueError("ask_followup called with empty missing list")

    client = get_client()
    system_prompt = load_prompt("ask_followup")

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": f"Missing slots: {missing}"}],
    )

    for block in response.content:
        if block.type == "text":
            return block.text.strip()

    raise RuntimeError(
        f"Claude returned no text content; got: {[b.type for b in response.content]}"
    )
