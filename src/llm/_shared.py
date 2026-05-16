"""Internal helpers shared by the three LLM call modules.

Caches the prompt files on disk and the Anthropic client. Kept separate
from __init__.py to avoid the circular-import dance with parse_brief /
ask_followup / compose that the __init__ exports trigger.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from anthropic import Anthropic

_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache(maxsize=8)
def load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def get_client() -> Anthropic:
    return Anthropic()
