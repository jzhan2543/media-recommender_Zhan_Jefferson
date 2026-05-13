"""Stage 0 FastAPI skeleton. Endpoint shape is read-only after commit.

Stream D fills the body — wires LangGraph (Stream B) into the request/response
flow and manages the in-memory session store.
"""

from __future__ import annotations

from fastapi import FastAPI

from src.schemas import ChatRequest, ChatResponse

app = FastAPI(title="Kargo Media Recommender")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Single chat endpoint.

    Stream D will:
      1. Look up or create GraphState for `request.session_id`.
      2. Append the user message; invoke the LangGraph (Stream B).
      3. Return the latest assistant message; populate `recommendation` when
         the graph reaches the compose_rationale terminal node.

    Stage 0 stub returns a fixed echo so the parallel streams can boot the
    server end-to-end.
    """
    return ChatResponse(
        session_id=request.session_id,
        content=f"[stage-0 stub] received: {request.message!r}",
        recommendation=None,
    )
