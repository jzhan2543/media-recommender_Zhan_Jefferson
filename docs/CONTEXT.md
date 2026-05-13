# Shared Context — Kargo Media Recommender

**Every parallel session reads this file first.** It freezes the design decisions, the file-ownership map, and the coordination rules so streams can build independently without colliding.

The single source of truth for *what* we're building is the case-study spec (`AI Engineer Case Study.docx`) and the approved plan at `~/.claude/plans/take-a-look-at-valiant-stardust.md`. This file is the *how*.

---

## Current state (as of 2026-05-13)

Stage 0 is **done**. The contracts (`src/schemas.py`, `src/tools.py` signatures, `api/main.py` endpoint shape) are committed and read-only. The five `docs/streams/STREAM_*.md` kickoff prompts and the integrator prompt are in place.

**Stubbed / pending (one per stream):**
- `src/tools.py` bodies + `src/data_loader.py` + `tests/test_tools.py` → Stream A
- `src/state.py` + `src/graph.py` + `tests/test_graph.py` → Stream B
- `src/llm/*` + `prompts/*` + `tests/test_llm_parse.py` → Stream C
- `api/main.py` body + `web/*` + `streamlit_app.py` → Stream D
- `docs/DEFENSE.md` + `docs/architecture.md` + `README.md` + `slides/*` + `src/cli.py` → Stream E

**Pre-flight before any stream runs:**
1. `git init` (or set up worktrees / separate clones). The coordination rules below assume some way to keep stream edits separate; the repo isn't initialized yet — ask the user which mechanism they want.
2. Create a venv and install deps: `uv pip install -e ".[dev]"` or `pip install -e ".[dev]"`.
3. Copy `.env.example` → `.env`, fill in `ANTHROPIC_API_KEY`.

---

## Mission

Build a chatbot that turns a free-text client brief into a Kargo product recommendation. Parse the brief, ask follow-ups for missing required slots (vertical, primary KPI, geo, budget), compute product benchmarks, estimate impressions from budget/CPM, check inventory, rank viable products by the requested KPI, and return a structured recommendation with rationale and rejected alternatives.

## Stack

- **Orchestration:** LangGraph (`StateGraph` with conditional edges for clarification loop)
- **LLM:** Anthropic SDK. `claude-sonnet-4-6` for parse + compose; `claude-haiku-4-5-20251001` for follow-ups. Prompt caching on parse system prompt.
- **API:** FastAPI + uvicorn, single `POST /chat` endpoint with in-memory session store
- **Frontend:** Vite + React + TS + Tailwind (Streamlit fallback in `streamlit_app.py`)
- **Data:** pandas DataFrames cached at module import
- **Tests:** pytest

## Data files (project root)

| File | Shape | Notes |
|---|---|---|
| `product_catalog.csv` | 6 rows | P001–P006, CPM $9–$32 |
| `campaign_history.csv` | 1,200 rows | 6 products × 5 verticals × 40 line items. **No geo dimension.** |
| `inventory_forecaster.csv` | 90 rows | 6 × 5 × 3 (product × vertical × geo). `inventory_risk` is 0–1 confidence (higher = more confident). |
| `client_briefs.json` | 7 briefs | 5 complete; #6 missing vertical; #7 missing KPI. |

Verticals: Retail, Finance, Travel, QSR, Entertainment. Geos: US, EMEA, APAC. KPIs: `ctr`, `in_view_rate`.

## Committed design decisions (DO NOT silently revise — escalate)

1. **`inventory_risk` = confidence multiplier on `available_imps`.** Viable iff `available_imps × inventory_risk ≥ required_imps`. Surface a `low_inventory_confidence` flag when `inventory_risk < 0.80`.
2. **Benchmarks volume-weighted (sum/sum) per (product, vertical), geo-agnostic.** No geo dimension in campaign history.
3. **Single product first, bundle only when scale forces it.** Bundle ≤3 KPI-ranked viable products only when no single product clears `required_imps`.
4. **LLM at the seams, deterministic at the core.** Claude does parse, follow-up wording, rationale prose. Python owns benchmarks, impression math, viability, ranking, bundling.
5. **In-memory session state** keyed by `session_id`. No DB.
6. **Non-streaming v1.** SSE is Stage 3.

Full rationale and rejected alternatives live in `docs/DEFENSE.md` (Stream E).

## Interface contracts (READ-ONLY after Stage 0)

- `src/schemas.py` — `ClientBrief`, `ProductBenchmark`, `Candidate`, `Recommendation`, `ChatRequest`, `ChatResponse`. Plus the literal types `Vertical`, `Geo`, `Kpi` and `REQUIRED_BRIEF_FIELDS`.
- `src/tools.py` — `compute_benchmark`, `estimate_impressions`, `check_inventory`, `rank_and_select`. Signatures locked; bodies are Stream A.
- `api/main.py` — `POST /chat` with `ChatRequest` → `ChatResponse`.

If you need to change a signature, **do not patch in place**. Raise it, fix Stage 0, re-broadcast.

## File ownership map (zero collisions)

| Path | Owner | Notes |
|---|---|---|
| `src/schemas.py` | Stage 0 | Read-only after commit |
| `src/tools.py` (signatures) | Stage 0 | Bodies are Stream A |
| `api/main.py` (skeleton + endpoint signature) | Stage 0 | Body is Stream D |
| `docs/CONTEXT.md` | Stage 0 | This file |
| `pyproject.toml`, `.env.example`, `.gitignore` | Stage 0 | |
| `src/data_loader.py`, `src/tools.py` (bodies), `tests/test_tools.py` | Stream A | |
| `src/state.py`, `src/graph.py`, `tests/test_graph.py` | Stream B | |
| `src/llm/__init__.py`, `src/llm/parse_brief.py`, `src/llm/ask_followup.py`, `src/llm/compose.py`, `prompts/*`, `tests/test_llm_parse.py` | Stream C | |
| `api/main.py` (body), `web/*`, `streamlit_app.py` | Stream D | |
| `docs/DEFENSE.md`, `docs/architecture.md`, `README.md`, `slides/*`, `src/cli.py` | Stream E | |

## Coordination rules

1. **Stage 0 lands first.** Single session, contracts only. After commit, the files in the Stage 0 row above are read-only for everyone.
2. **Each stream gets its own branch** off Stage 0's commit. Suggested names: `stream/a-tools`, `stream/b-graph`, `stream/c-llm`, `stream/d-app`, `stream/e-docs`.
3. **No stream edits another stream's files.** If a contract change is required, raise it — don't patch in place.
4. **Stage 2 is a single integrator session.** Pulls all branches, wires real deps in, runs the 7-brief end-to-end smoke test.
5. **Stream E (docs/deck) can fork at Stage 0** and update as the others land; it depends on decisions, not on running code.

## Verification (every stream runs before declaring done)

- `python -c "from src.schemas import *; from src.tools import *"` — contracts import cleanly.
- `uvicorn api.main:app --reload` — server boots.
- `pytest -q` — your stream's tests pass.
- Pasted into the UI (when Stream D lands), all 7 sample briefs round-trip with the expected clarification turns for #6 and #7.
