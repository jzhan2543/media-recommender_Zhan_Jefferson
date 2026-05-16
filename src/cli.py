"""Headless quickstart for the Kargo media recommender.

Usage:
    python -m src.cli "Acme Shoes is a Retail advertiser in the US with $30K caring about CTR"

Runs the brief through the LangGraph end-to-end and prints the resulting
``Recommendation`` as indented JSON to stdout.

If the graph hasn't been integrated yet (Stage 2 of the parallel build), this
falls back to a clear stub message so the CLI is importable and runnable on
any branch — no ImportError at the top level.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from typing import Any


_STAGE2_NOT_INTEGRATED_MSG = (
    "[stub] Stage 2 hasn't integrated the graph yet — could not import a runnable "
    "`src.graph`. Returning a placeholder. Once Stream B (graph) and Stream C (LLM) "
    "are merged into this branch, this CLI will run the brief end-to-end."
)


def _try_import_graph() -> Any | None:
    """Import the LangGraph entry point, or return None if unavailable.

    Stream B owns ``src/graph.py`` and exposes a compiled graph object plus an
    ``initial_state(message: str, session_id: str)`` helper. Both names are
    aspirational at this stream's branch — we tolerate either being missing.
    """
    try:
        from src import graph as graph_module  # type: ignore
    except Exception:  # pragma: no cover — exercised only when Stream B absent
        return None
    return graph_module


def _run_via_graph(graph_module: Any, brief: str, session_id: str) -> dict[str, Any]:
    """Invoke the graph and extract the Recommendation as a dict.

    We don't pin Stream B's exact API surface — we look for a few plausible
    shapes (a compiled `graph` object with `.invoke`, or a `run(message,
    session_id)` helper). If none match, we surface the stub message rather
    than crashing.
    """
    compiled = getattr(graph_module, "graph", None) or getattr(graph_module, "compiled_graph", None)
    run_fn = getattr(graph_module, "run", None)

    if run_fn is not None:
        result = run_fn(message=brief, session_id=session_id)
    elif compiled is not None and hasattr(compiled, "invoke"):
        initial = {"messages": [{"role": "user", "content": brief}], "session_id": session_id}
        # Stream B may also expose an `initial_state(...)` factory; prefer it.
        factory = getattr(graph_module, "initial_state", None)
        if callable(factory):
            initial = factory(message=brief, session_id=session_id)
        result = compiled.invoke(initial)
    else:
        return {"error": _STAGE2_NOT_INTEGRATED_MSG, "brief": brief}

    recommendation = _extract_recommendation(result)
    if recommendation is None:
        return {"error": _STAGE2_NOT_INTEGRATED_MSG, "brief": brief, "raw_state": _to_jsonable(result)}
    return recommendation


def _extract_recommendation(result: Any) -> dict[str, Any] | None:
    """Pull a Recommendation out of whatever shape the graph returned."""
    if result is None:
        return None
    # pydantic model directly
    if hasattr(result, "model_dump") and result.__class__.__name__ == "Recommendation":
        return result.model_dump(mode="json")
    # dict-shaped GraphState with a `recommendation` field
    if isinstance(result, dict):
        rec = result.get("recommendation") or result.get("final_recommendation")
        if rec is None:
            return None
        if hasattr(rec, "model_dump"):
            return rec.model_dump(mode="json")
        if isinstance(rec, dict):
            return rec
    return None


def _to_jsonable(obj: Any) -> Any:
    """Best-effort JSON-safe coercion for the raw_state debug payload."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return repr(obj)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Run a client brief through the Kargo media recommender end-to-end.",
    )
    parser.add_argument("brief", help="The free-text client brief to recommend against.")
    parser.add_argument(
        "--session-id",
        default=None,
        help="Session ID (defaults to a fresh UUID).",
    )
    args = parser.parse_args(argv)

    session_id = args.session_id or str(uuid.uuid4())

    graph_module = _try_import_graph()
    if graph_module is None:
        payload = {"error": _STAGE2_NOT_INTEGRATED_MSG, "brief": args.brief, "session_id": session_id}
        print(json.dumps(payload, indent=2))
        return 0

    if not os.environ.get("ANTHROPIC_API_KEY"):
        # The graph will fail when it hits the first Claude call. Surface the
        # cause up-front instead of producing a confusing stack trace.
        payload = {
            "error": "ANTHROPIC_API_KEY is not set; the graph will fail at the parse_brief node.",
            "brief": args.brief,
            "session_id": session_id,
        }
        print(json.dumps(payload, indent=2))
        return 2

    try:
        result = _run_via_graph(graph_module, args.brief, session_id)
    except Exception as exc:
        payload = {
            "error": f"Graph invocation failed: {type(exc).__name__}: {exc}",
            "brief": args.brief,
            "session_id": session_id,
        }
        print(json.dumps(payload, indent=2))
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
