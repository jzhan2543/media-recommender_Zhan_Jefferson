"""GraphState + helpers for the LangGraph orchestration in src.graph.

`GraphState` is the only state shape that flows between nodes. The helpers
encapsulate the few non-trivial mutations (latest user message, brief merge,
recommendation construction) so the node bodies stay short and readable.
"""

from __future__ import annotations

from operator import add
from typing import Annotated, TypedDict

from src.schemas import Candidate, ClientBrief, Recommendation


class GraphState(TypedDict, total=False):
    """Per-session state threaded through every graph node.

    Reducers:
      - `messages` uses `operator.add`, so nodes append by returning the new
        messages only (not the full history).
      - All other fields are overwritten by whatever a node returns.

    `awaiting_user` flips to True after ask_followup and back to False once
    parse_brief consumes the user's reply. The FastAPI layer can read it to
    decide whether to expect more input before invoking the graph again.
    """

    session_id: str
    messages: Annotated[list[dict], add]
    brief: ClientBrief
    candidates: list[Candidate]
    recommendation: Recommendation | None
    flags: list[str]
    awaiting_user: bool


def new_state(session_id: str) -> GraphState:
    """Empty state for a fresh session."""
    return GraphState(
        session_id=session_id,
        messages=[],
        brief=ClientBrief(),
        candidates=[],
        recommendation=None,
        flags=[],
        awaiting_user=False,
    )


def with_user_message(state: GraphState, content: str) -> GraphState:
    """Return a new state with the user message appended.

    Used by the FastAPI layer (Stream D) before invoking the graph: each user
    turn starts by pushing the new message onto the state, then the graph
    re-enters at parse_brief.
    """
    return {
        **state,
        "messages": state.get("messages", []) + [{"role": "user", "content": content}],
        "awaiting_user": False,
    }


def latest_user_message(state: GraphState) -> str | None:
    """Most recent message with role=='user', or None if there is none."""
    for msg in reversed(state.get("messages", [])):
        if msg.get("role") == "user":
            return msg.get("content")
    return None


def merge_brief(existing: ClientBrief, incoming: ClientBrief) -> ClientBrief:
    """Overlay non-None fields from `incoming` onto `existing`.

    Why: parse_brief is called on every user message, including replies to
    clarification questions. Those replies only contain the missing field(s),
    so a naive overwrite would wipe out the fields we already had.
    """
    base = existing.model_dump()
    base.update({k: v for k, v in incoming.model_dump().items() if v is not None})
    return ClientBrief(**base)
