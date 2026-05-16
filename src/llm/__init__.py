"""LLM-bounded entry points for the Kargo recommender.

Three isolated calls, each backed by its own prompt under prompts/:
  - parse_brief: structured tool-use extraction from free text
  - ask_followup: one short polite clarifying question
  - compose: rationale prose for a decided Recommendation

All three load their prompt from prompts/<name>.md and share a single
Anthropic client (see _shared.py). See prompts/*.md for the per-call contract.
"""

from src.llm.ask_followup import ask_followup
from src.llm.compose import compose
from src.llm.parse_brief import parse_brief

__all__ = ["parse_brief", "ask_followup", "compose"]
