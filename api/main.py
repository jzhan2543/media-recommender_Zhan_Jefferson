"""FastAPI entrypoint for the Kargo Media Recommender.

`POST /chat` accepts a (session_id, message) pair, threads it through the
LangGraph in `src.graph`, and returns the assistant turn plus any newly
produced `Recommendation`. Session state is held in-memory keyed by
session_id — fine for a single-process demo, not for production.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.graph import build_graph
from src.schemas import ChatRequest, ChatResponse
from src.state import GraphState, new_state, with_user_message

app = FastAPI(title="Kargo Media Recommender")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


session_store: dict[str, GraphState] = {}

# Compile the graph once at import time. The compiled object is reused for
# every request — `invoke` accepts a fresh state per call.
_graph = build_graph()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "graph"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or uuid.uuid4().hex

    state = session_store.get(session_id) or new_state(session_id)
    state = with_user_message(state, request.message)

    final_state: dict[str, Any] = _graph.invoke(state)
    session_store[session_id] = final_state  # type: ignore[assignment]

    messages = final_state.get("messages", [])
    # The graph appends one assistant message per terminal node (ask_followup
    # or compose_rationale). Pick the most recent assistant turn.
    assistant_content = ""
    for msg in reversed(messages):
        if msg.get("role") == "assistant":
            assistant_content = msg.get("content", "")
            break

    recommendation = final_state.get("recommendation")
    # Only surface a recommendation that has a rationale — otherwise it's the
    # intermediate snapshot from rank_and_bundle that compose_rationale hasn't
    # finished filling in (would only be visible if the graph halted mid-flow).
    if recommendation is not None and not getattr(recommendation, "rationale", ""):
        recommendation = None

    return ChatResponse(
        session_id=session_id,
        content=assistant_content,
        recommendation=recommendation,
    )
