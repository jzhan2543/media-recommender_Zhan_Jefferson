# Stage 2 — Integration

You're the integrator session. Streams A–D have landed on their branches; your job is to merge them, wire real implementations together, and pass the 7-brief end-to-end smoke test.

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md`
2. `docs/CONTEXT.md`
3. Each stream's branch — skim what they shipped before merging.

## Tasks

1. **Merge order** (lowest blast radius first):
   - Stream A → main (tool bodies, no contract changes expected)
   - Stream C → main (LLM functions, independent of A)
   - Stream B → main (graph; now both A and C are real, so test_graph should pass with mocks removed where reasonable)
   - Stream D → main (app wraps it all)
   - Stream E → main (docs, no code conflicts)
2. **Resolve merge conflicts** — if any stream patched a contract in `src/schemas.py` / `src/tools.py` (signatures) / `api/main.py` (endpoint shape), revert their change and have them re-raise upstream. Contracts are read-only after Stage 0.
3. **Wire real deps into the graph.** In `src/graph.py`, ensure node functions call the real `src.tools.*` and `src.llm.*` modules (no leftover stubs).
4. **Wire graph into FastAPI.** In `api/main.py`, remove the `USE_STUB_GRAPH` branch (if any) once the graph is verified.
5. **Wire frontend to backend.** With both servers running, confirm a brief sent from the React app produces a real `Recommendation`.

## End-to-end smoke test (the gate)

Run each of the 7 sample briefs through the UI and confirm:

- **Brief #1 (Acme Shoes, Retail, US, $30K, CTR):** single-product recommendation; Display-class products favored on CTR; rationale mentions the pick + at least one rejected alternative.
- **Brief #2 (Burger Bazaar, QSR, US, $15K, in-view, ≥800K impressions):** required_imps = 800K drives Video Spotlight or Attention Builder; check whether risk-adjusted impressions clear 800K.
- **Brief #3 (CineVerse, Entertainment, EMEA, $40K, CTR):** larger budget; consider whether Premium Takeover ($32 CPM) is viable on CTR.
- **Brief #4 (Stellar Bank, Finance, US, $20K, CTR, ≥800K):** tight $20K with 800K floor — should trigger bundling or a "barely viable" flag.
- **Brief #5 (Wanderlust Air, Travel, APAC, $18K, in-view, ≥850K):** APAC inventory tighter (P002 Travel APAC has only 250K available — confirm rejection reason mentions it).
- **Brief #6 (mobile app, US, $25K, in-view, NO VERTICAL):** first turn → clarification question asking for vertical; second turn (user says e.g. "Entertainment") → recommendation.
- **Brief #7 (Finance brand, EMEA, $25K, NO KPI):** first turn → clarification question asking for KPI; second turn → recommendation.

For each, check that the rationale prose actually matches the structured Recommendation (no hallucination of products that aren't in `selected`).

## Verify

```bash
pytest -q                                 # all stream tests pass
uvicorn api.main:app --reload &
cd web && npm run dev &
# manually paste each of the 7 briefs
python -m src.cli "<brief>"               # headless variant
```

## Done when
- All 7 sample briefs round-trip end-to-end through the UI with sensible recommendations.
- `pytest -q` passes.
- The headless CLI (`python -m src.cli "<brief>"`) produces a valid `Recommendation` JSON.
- A short integration commit message summarizes which branches merged and any contract changes.
