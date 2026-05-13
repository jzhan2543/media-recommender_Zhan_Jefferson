# Stage 0 — Contracts (already done if you're reading this in a populated repo)

You're kicking off the Kargo AI Engineer case study. Project root: this directory.

If `src/schemas.py`, `src/tools.py`, `api/main.py`, and `docs/CONTEXT.md` all already exist with non-stub content, **Stage 0 is done** — go pick a stream prompt from this directory.

If you're starting from scratch:

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md` — the approved plan
2. `AI Engineer Case Study.docx` — the spec
3. `client_briefs.json`, plus the top 5 rows of each CSV

## Tasks (do ONLY these — no implementation logic)

1. Create directory layout: `src/`, `src/llm/`, `api/`, `tests/`, `prompts/`, `docs/streams/`, `web/`, `slides/`, each with an `__init__.py` where Python expects one.
2. `pyproject.toml` — Python ≥3.11; pin `anthropic`, `langgraph`, `pandas`, `pydantic`, `fastapi`, `uvicorn[standard]`, `python-dotenv`, `streamlit`; dev extras: `pytest`, `pytest-asyncio`, `httpx`, `ruff`.
3. `.env.example` — `ANTHROPIC_API_KEY=`, model env vars (`CLAUDE_PARSE_MODEL=claude-sonnet-4-6`, `CLAUDE_COMPOSE_MODEL=claude-sonnet-4-6`, `CLAUDE_FOLLOWUP_MODEL=claude-haiku-4-5-20251001`), `API_HOST`, `API_PORT`.
4. `.gitignore` — Python cruft, `.venv`, `node_modules`, `dist`, `.env`, `.DS_Store`.
5. `src/schemas.py` — pydantic models per the plan's "Interface contracts" section, VERBATIM (`ClientBrief`, `ProductBenchmark`, `Candidate`, `Recommendation`, plus `ChatRequest` / `ChatResponse`). Include `REQUIRED_BRIEF_FIELDS` and `ClientBrief.missing_required()`.
6. `src/tools.py` — four function signatures (`compute_benchmark`, `estimate_impressions`, `check_inventory`, `rank_and_select`) with type hints + docstrings + `raise NotImplementedError("Stream A")`. NO BODIES.
7. `api/main.py` — FastAPI skeleton with `POST /chat` (request `ChatRequest`, response `ChatResponse`) returning a stub response. Add a `GET /health` for smoke-testing.
8. `docs/CONTEXT.md` — recite (a) the six design decisions, (b) the file-ownership map, (c) the coordination rules — all from the plan.

## Verify before declaring done

```bash
python -c "from src.schemas import ClientBrief, Recommendation, ChatRequest, ChatResponse; print('schemas OK')"
python -c "from src.tools import compute_benchmark, estimate_impressions, check_inventory, rank_and_select; print('tools OK')"
uvicorn api.main:app --reload  # boots; Ctrl-C
curl -s http://127.0.0.1:8000/health  # → {"status":"ok"}
pytest --collect-only  # no tests yet, but pytest discovers tests/ without errors
```

## Hard constraints

- Do NOT implement tool bodies, the graph, LLM calls, or UI logic.
- Do NOT modify the data CSVs or the briefs JSON.
- After commit, `src/schemas.py` + `src/tools.py` signatures + `api/main.py` endpoint shape are READ-ONLY for downstream streams.
