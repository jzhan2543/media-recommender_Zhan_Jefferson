# Stream D — App / UI (FastAPI + React, Streamlit fallback)

You're working in parallel with 4 other Claude Code sessions on the Kargo case study. Branch from `main` after Stage 0 has landed.

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md`
2. `docs/CONTEXT.md`
3. `src/schemas.py` and `api/main.py` (skeleton — endpoint shape READ-ONLY)

## You own
- `api/main.py` (body — keep request/response signature exactly as Stage 0 left it)
- `web/*` (Vite + React + TS scaffold)
- `streamlit_app.py` (fallback)

You must NOT touch: `src/*` (except importing), `docs/*`, `slides/*`, `prompts/*`. The graph and tools may still be stubs — mock them in your dev path.

## Tasks

### 1. `api/main.py` body

```python
session_store: dict[str, GraphState] = {}

@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    state = session_store.setdefault(request.session_id, new_state(...))
    append_message(state, role="user", content=request.message)
    final_state = build_graph().invoke(state)
    session_store[request.session_id] = final_state
    last = final_state["messages"][-1]
    return ChatResponse(
        session_id=request.session_id,
        content=last["content"],
        recommendation=final_state.get("recommendation"),
    )
```

Until Stream B's graph is real, wrap `build_graph().invoke` in a try/except that falls back to a hard-coded stub so the frontend can be built. Hide the stub behind `if os.environ.get("USE_STUB_GRAPH"): ...`.

Add CORS middleware allowing `http://localhost:5173` (Vite default).

### 2. `web/` — Vite + React + TS + Tailwind

```
web/
  package.json
  tsconfig.json
  vite.config.ts
  index.html
  tailwind.config.js
  postcss.config.js
  src/
    main.tsx
    App.tsx
    api.ts                  # POST /chat client
    types.ts                # mirrors src/schemas.py shapes
    components/
      ChatPane.tsx          # message list + input
      RecommendationCard.tsx
      InterpretedBrief.tsx
      RejectedAlternatives.tsx
```

**RecommendationCard layout (top to bottom):**

1. Interpreted brief (kv table: Advertiser, Vertical, KPI, Geo, Budget, Impression goal).
2. **Selected** — if single: product name + CPM + benchmark (CTR / in-view rate) + estimated impressions + risk-adjusted impressions vs required. If bundle: list of products with the same fields, plus a "Bundled for scale" badge.
3. **Rejected alternatives** — accordion with product name + rejection reason.
4. **Rationale** — paragraph.
5. **Flags** — pill row (`bundled_for_scale`, `low_inventory_confidence`).

Keep styling minimal — Tailwind utility classes, no shadcn, no router, no auth. Use a stable `session_id` per browser tab (UUID stored in `localStorage`).

### 3. `streamlit_app.py` fallback

Single-file Streamlit chat that:
- POSTs to the FastAPI backend if `API_HOST` env var is set.
- Otherwise imports `build_graph` directly and runs it in-process.
- Renders the same `Recommendation` shape with `st.json` + `st.table` for the brief and a styled `st.container` for the top pick.

This is insurance — keep it working but don't over-invest.

## Verify

Backend:
```bash
uvicorn api.main:app --reload
curl -s -X POST http://127.0.0.1:8000/chat \
  -H 'content-type: application/json' \
  -d '{"session_id":"smoke","message":"Acme Shoes is a Retail advertiser in the US with $30K and cares about CTR."}'
# returns a stubbed assistant message; once Stream B+C land, returns a real Recommendation
```

Frontend:
```bash
cd web && npm install && npm run dev
# open http://localhost:5173, paste each of the 7 briefs
```

Fallback:
```bash
streamlit run streamlit_app.py
```

## Done when
- `uvicorn` boots `/chat` and `/health` returns OK.
- React app loads at `localhost:5173`, sends messages to the backend, renders the assistant reply and (when present) the `RecommendationCard`.
- All 7 briefs round-trip cleanly through the UI against a mocked or real graph.
- Streamlit fallback works against the same backend.
