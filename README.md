# Kargo Media Recommender

A chatbot that turns a free-text client brief into a Kargo product recommendation. The strategist types something like "Acme Shoes is a Retail advertiser in the US with $30K, caring about CTR" and gets back a structured pick — top product, KPI benchmarks, risk-adjusted impressions, rejected alternatives, and a short rationale. Built on LangGraph + Claude (Sonnet 4.6 for parse and compose, Haiku 4.5 for follow-ups) with a FastAPI backend and a React UI. **LLM at the seams, deterministic at the core** — the LLM never picks the product, it only parses the brief and narrates the pick.

## Quickstart

Prereqs: Python 3.11+, Node 18+ (for the React UI), an Anthropic API key.

```bash
# 1. Clone and enter the project root
cd "Kargo AI Engineer Case Study"

# 2. Configure the API key
cp .env.example .env
# edit .env and fill in ANTHROPIC_API_KEY

# 3. Install Python deps (pick one)
uv pip install -e ".[dev]"
# or
pip install -e ".[dev]"

# 4. Run the FastAPI backend
uvicorn api.main:app --reload
# server listens on http://127.0.0.1:8000

# 5. (In a separate shell) run the React UI
cd web
npm install
npm run dev
# UI listens on http://localhost:5173
```

### Streamlit fallback

If the React UI isn't building, a Streamlit alternative is available:

```bash
streamlit run streamlit_app.py
```

### Headless CLI

For demos and smoke tests:

```bash
python -m src.cli "Acme Shoes is a Retail advertiser in the US with \$30K caring about CTR"
```

Prints the `Recommendation` as JSON.

## Architecture

LangGraph `StateGraph` with seven nodes: `parse_brief → (needs_clarification?) → ask_followup → compute_benchmarks → estimate_impressions → check_inventory → rank_and_bundle → compose_rationale`. The pink nodes call Claude; the blue nodes are pure Python over three pandas DataFrames. See [`docs/architecture.md`](docs/architecture.md) for the rendered diagrams.

> **Diagram rendering.** The Mermaid sources in `docs/architecture.md` and `docs/DEFENSE.md` render inline on GitHub and in most Markdown viewers (VS Code, Cursor, Obsidian). A static PNG is not committed — `mmdc` (the Mermaid CLI) was not available in the build environment and the heads-up was to ship Mermaid source only. To render locally: `npm install -g @mermaid-js/mermaid-cli && mmdc -i docs/architecture.md -o docs/architecture.png` (needs Node 18+).

## Design decisions

The single source of truth is [`docs/DEFENSE.md`](docs/DEFENSE.md). The headlines:

- **`inventory_risk` is a confidence multiplier**, not a hard threshold. Viable iff `available_imps × inventory_risk ≥ required_imps`.
- **Benchmarks are volume-weighted** (sum/sum per `(product, vertical)`), geo-agnostic because the campaign-history data has no geo column.
- **Single product first, bundle only when scale forces it.** Up to 3 KPI-ranked products; surface a `bundled_for_scale` flag when bundling fires.
- **LLM at the seams, deterministic at the core.** Claude parses, asks follow-ups, writes rationale. Python ranks.
- **Sonnet 4.6 for parse + compose, Haiku 4.5 for follow-ups.** Prompt caching on the parse system message.
- **In-memory session state**, non-streaming v1. Both deferred — see DEFENSE §7.

The slide deck in [`slides/`](slides/) is a curated subset of DEFENSE.md.

## Tests

```bash
pytest -q
```

Unit tests live in `tests/`:
- `tests/test_tools.py` — deterministic tool tests (Stream A: 138 tests on a fully-loaded branch).
- `tests/test_graph.py` — LangGraph routing tests with mocked LLM + tools.
- `tests/test_llm_parse.py` — golden-file tests for `parse_brief` on the 7 sample briefs.

## Repo layout

```
src/
  schemas.py            # pydantic contracts (read-only after Stage 0)
  data_loader.py        # CSV → DataFrame at import
  tools.py              # compute_benchmark, estimate_impressions, check_inventory, rank_and_select
  state.py              # LangGraph GraphState
  graph.py              # StateGraph wiring
  llm/                  # parse_brief, ask_followup, compose_rationale
  cli.py                # headless quickstart
api/
  main.py               # FastAPI POST /chat
web/                    # Vite + React + TS + Tailwind UI
streamlit_app.py        # fallback UI
prompts/                # Markdown system prompts for the three Claude calls
tests/                  # pytest
docs/
  CONTEXT.md            # shared decisions + file-ownership map (parallel-build coordination doc)
  DEFENSE.md            # long-form decision document (source of truth)
  architecture.md       # Mermaid diagrams (rendered inline on GitHub)
slides/                 # deck (curated subset of DEFENSE.md)
```

## License

Case-study project. Not for production use.
