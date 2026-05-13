# Stream B — LangGraph orchestration

You're working in parallel with 4 other Claude Code sessions on the Kargo case study. Branch from `main` after Stage 0 has landed.

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md`
2. `docs/CONTEXT.md`
3. `src/schemas.py` and `src/tools.py` (signatures — READ-ONLY)

## You own
- `src/state.py`
- `src/graph.py`
- `tests/test_graph.py`

You must NOT touch: `src/data_loader.py`, `src/tools.py` (bodies), `src/llm/*`, `api/main.py`, `web/*`, `docs/*`, `slides/*`, `prompts/*`.

Stream A's tool bodies may still raise `NotImplementedError`. Stream C's LLM functions may not exist yet. **Mock both in your tests** via `unittest.mock.patch`. Import them by their target path so they're patchable.

## Tasks

### 1. `src/state.py`

A TypedDict (or pydantic `BaseModel`) `GraphState` with at least:

```python
class GraphState(TypedDict):
    messages: list[dict]                  # [{"role": "user"|"assistant", "content": str}]
    brief: ClientBrief                    # current parsed brief, fields may be None
    candidates: list[Candidate]           # built after benchmark/estimate/inventory
    recommendation: Recommendation | None # set on terminal node
    flags: list[str]                      # e.g. ["bundled_for_scale", "low_inventory_confidence"]
    awaiting_user: bool                   # True after ask_followup, False otherwise
```

Helpers welcome (`new_state(session_id) -> GraphState`, `append_message(state, role, content)`).

### 2. `src/graph.py`

A `langgraph.graph.StateGraph` built around `GraphState`. Nodes:

- `parse_brief` — calls `src.llm.parse_brief.parse_brief(latest_user_message)`; merges the new `ClientBrief` into `state["brief"]` (only overwrite fields the LLM filled).
- `needs_clarification` — pure routing function; returns `"ask_followup"` if `state["brief"].missing_required()` is non-empty, else `"compute_benchmarks"`.
- `ask_followup` — calls `src.llm.ask_followup.ask_followup(missing_fields)`, appends the question as an assistant message, sets `awaiting_user = True`, and HALTS (waiting for the user to send the next message — the next graph invocation re-enters at `parse_brief`).
- `compute_benchmarks` — for each product in the catalog, call `compute_benchmark(product_id, brief.vertical)` and build partial `Candidate`s.
- `estimate_impressions` — fill `estimated_impressions` per candidate using `brief.budget_usd` and the product's CPM. Set `required_imps = max(brief.impression_goal or 0, estimated_impressions_at_lowest_cpm)` — actually: required is brief-level not candidate-level. **Decision:** required_imps = `max(brief.impression_goal or 0, ceil(brief.budget_usd / median_cpm * 1000))` once, then attached to each Candidate. Document whichever choice you make in `docs/DEFENSE.md` via a comment on the PR. (Default: required = `brief.impression_goal` if set, else `int(brief.budget_usd / candidate.cpm * 1000)` per-candidate. This keeps the per-product viability check honest.)
- `check_inventory` — for each candidate, call `check_inventory(product_id, brief.vertical, brief.geo)` and populate `available_imps`, `inventory_risk`. Compute `risk_adjusted_imps` and `viable` here, OR defer to rank_and_select — keep one source of truth.
- `rank_and_bundle` — call `rank_and_select(candidates, brief.primary_kpi, required_imps)` → `(selected, rejected)`. Set flags (`bundled_for_scale` if len(selected) > 1; `low_inventory_confidence` if any selected has inventory_risk < 0.80).
- `compose_rationale` — call `src.llm.compose.compose(recommendation_without_rationale)`. Set `state["recommendation"]` and append the assistant message.

Edges:

```
START → parse_brief
parse_brief → needs_clarification (conditional)
needs_clarification → ask_followup OR compute_benchmarks
ask_followup → END  (awaiting user input)
compute_benchmarks → estimate_impressions → check_inventory → rank_and_bundle → compose_rationale → END
```

Export `build_graph()` returning the compiled graph. For Stage 2 wiring, the graph should accept a starting `GraphState` and return the final `GraphState`.

### 3. `tests/test_graph.py`

For each of the 7 sample briefs, fixture an initial `GraphState` with the user's brief as a single message. Patch `src.llm.parse_brief.parse_brief`, `src.llm.ask_followup.ask_followup`, `src.llm.compose.compose`, and the four tools in `src.tools`. Assert:

- Briefs #1–#5: graph reaches `compose_rationale` in one pass, no `ask_followup`.
- Brief #6 (missing vertical): first invocation halts at `ask_followup` with a question containing "vertical"; second invocation (after user replies "Retail") reaches `compose_rationale`.
- Brief #7 (missing KPI): same shape — halts at `ask_followup`, resumes on reply.

## Verify

```bash
pytest tests/test_graph.py -q
```

All routing tests pass with mocked dependencies. No real LLM or pandas access in this layer.

## Done when
- `from src.graph import build_graph; g = build_graph()` succeeds.
- All routing tests pass.
- The graph cleanly halts after `ask_followup` and resumes on next invocation (no infinite loops).
