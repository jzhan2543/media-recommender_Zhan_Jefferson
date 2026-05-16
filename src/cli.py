"""Headless quickstart for the Kargo media recommender.

Usage:
    python -m src.cli "Acme Shoes is a Retail advertiser in the US with $30K caring about CTR"

Runs the brief through the LangGraph end-to-end and prints the resulting
``Recommendation`` as indented JSON to stdout. If the brief is incomplete
(missing vertical, KPI, geo, or budget) the graph halts at ask_followup and
the printed payload carries the clarification question rather than a
Recommendation; pipe in an answer with ``--session-id`` to resume.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from typing import Any

from src.graph import build_graph
from src.state import new_state, with_user_message


def _to_jsonable(obj: Any) -> Any:
    """Best-effort JSON-safe coercion for pydantic / dict / list payloads."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return repr(obj)


def _latest_assistant_message(messages: list[dict]) -> str:
    for msg in reversed(messages or []):
        if msg.get("role") == "assistant":
            return msg.get("content", "")
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Run a client brief through the Kargo media recommender end-to-end.",
    )
    parser.add_argument("brief", help="The free-text client brief to recommend against.")
    parser.add_argument(
        "--session-id",
        default=None,
        help="Session ID (defaults to a fresh UUID). Reuse across turns to resume a clarification.",
    )
    args = parser.parse_args(argv)

    session_id = args.session_id or str(uuid.uuid4())

    if not os.environ.get("ANTHROPIC_API_KEY"):
        payload = {
            "error": "ANTHROPIC_API_KEY is not set; the graph will fail at the parse_brief node.",
            "brief": args.brief,
            "session_id": session_id,
        }
        print(json.dumps(payload, indent=2))
        return 2

    try:
        graph = build_graph()
        state = with_user_message(new_state(session_id), args.brief)
        final = graph.invoke(state)
    except Exception as exc:
        payload = {
            "error": f"Graph invocation failed: {type(exc).__name__}: {exc}",
            "brief": args.brief,
            "session_id": session_id,
        }
        print(json.dumps(payload, indent=2))
        return 1

    recommendation = final.get("recommendation")
    if recommendation is not None and getattr(recommendation, "rationale", ""):
        print(json.dumps(_to_jsonable(recommendation), indent=2))
        return 0

    # Graph halted at ask_followup — surface the question + session id so the
    # caller can resume.
    payload = {
        "session_id": session_id,
        "awaiting_user": bool(final.get("awaiting_user")),
        "assistant": _latest_assistant_message(final.get("messages", [])),
        "interpreted_brief": _to_jsonable(final.get("brief")),
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
