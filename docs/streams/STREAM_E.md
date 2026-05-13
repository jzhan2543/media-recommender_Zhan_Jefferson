# Stream E — Defense doc / README / architecture diagram / slide deck / CLI

You're working in parallel with 4 other Claude Code sessions on the Kargo case study. Can start as soon as Stage 0 lands.

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md` — your blueprint
2. `AI Engineer Case Study.docx` — the spec
3. `docs/CONTEXT.md`

## You own
- `docs/DEFENSE.md` (source of truth — the deliverable that explains every decision)
- `docs/architecture.md` (Mermaid source + rendered PNG embedded in DEFENSE.md)
- `README.md`
- `slides/` (deck, curated subset of DEFENSE.md)
- `src/cli.py` (the only source-code file you own — a headless quickstart)

You must NOT touch: `src/schemas.py`, `src/tools.py`, `src/state.py`, `src/graph.py`, `src/llm/*`, `api/main.py`, `web/*`, `prompts/*`, `tests/*`.

## Tasks

### 1. `docs/DEFENSE.md` (8 sections)

This is the most important deliverable in this stream. Be thorough.

1. **Problem framing.** What a media strategist actually does, why mapping a free-text brief to a Kargo product is a real bottleneck (volume of briefs × variation in how clients phrase needs), and what "good" looks like (fast, defensible, auditable).

2. **Interpreted requirements.** What the spec says vs. what we're inferring (geo-agnostic benchmarks because campaign_history has no geo column; `inventory_risk` defined as a confidence score despite the misleading name) vs. what we're explicitly not building (no time dimension in inventory, no multi-turn brief revision, no DB-backed sessions).

3. **Architecture.** Embed the rendered PNG from `docs/architecture.md`. Walk the reader through the LangGraph node diagram + the LLM-vs-deterministic boundary + the data flow (CSV → DataFrame → tool → state → response).

4. **Design choices — one subsection per decision.** For each: the decision, the alternatives considered, why we picked this one, what we give up. Cover at minimum:
   - **`inventory_risk` handling** — multiplier (chosen) vs hard threshold vs hybrid. Why a multiplier degrades gracefully and a threshold throws away usable supply at the margin.
   - **Benchmark aggregation** — volume-weighted (chosen) vs per-row average. Why per-row averaging over-weights tiny line items.
   - **Bundling policy** — single-first (chosen) vs always-bundle. Why default-bundling erodes the strategist's ability to reason about a single pick.
   - **LLM boundary** — LLM-at-seams (chosen) vs LLM-orchestrated vs pure rules. Auditability and cost arguments for this hybrid.
   - **Framework choice** — LangGraph (chosen) vs LangChain vs PydanticAI vs hand-rolled. Why explicit state + conditional edges matter for the clarification loop.
   - **Model choice** — Sonnet 4.6 for parse+compose, Haiku 4.5 for follow-ups; why not Opus 4.7 (cost) or pure Haiku (parse accuracy).
   - **UI** — React+Vite (chosen) vs Streamlit vs Gradio. Why React for the recommendation card layout; why Streamlit kept as a fallback.
   - **State** — in-memory (chosen) vs Redis vs SQLite. Why a single-process demo doesn't need persistence yet.
   - **Streaming** — off in v1; why deferred.

5. **Tradeoffs explicitly accepted.** Cost per turn (do a back-of-envelope: parse ~500 tokens in/200 out × Sonnet rate + compose ~800/300 = $X). Latency floor (parse + compose round trips ≈ 1.5–2s on Sonnet 4.6). Brittleness to out-of-distribution briefs. Geo-blind benchmarks. No time dimension.

6. **Agentic vs. programmatic.** Side-by-side table comparing this build against a hypothetical pure-rules system with a structured form UI. Include the column suggested in the plan (free-text input, missing info handling, determinism, auditability, cost, latency, extensibility, novel phrasing, failure mode). Close with: **"agentic at the seams, deterministic at the core" is the right tradeoff because the input is unstructured English but the decision logic is auditable arithmetic.**

7. **Potential improvements (1 / 3 / 6 weeks).**
   - 1 week: SSE streaming; eval harness over a labeled brief set; cost/latency observability.
   - 3 weeks: time-dimensioned inventory; geo-aware benchmarks; bundle budget allocation.
   - 6 weeks: retrieval over a real product catalog; multi-turn brief revision; LangSmith tracing in prod.

8. **Limitations & risks.** Hallucinated parsing on adversarial briefs (mitigation: tool-use schema constraint + golden-file regression). Single-process state. No auth / rate limiting / PII handling. No model fallback if Anthropic API is down.

### 2. `docs/architecture.md`

Mermaid source for two diagrams:
- LangGraph node graph (matches `src/graph.py`).
- LLM-vs-deterministic boundary overlay (which nodes call Claude, which are pure Python).

Render with `mmdc` or screenshot, save as `docs/architecture.png`, embed in DEFENSE.md.

### 3. `README.md`

Sections:
- **What it is** (1 paragraph)
- **Quickstart** — `cp .env.example .env`, fill in `ANTHROPIC_API_KEY`, `uv pip install -e ".[dev]"` (or `pip install -e ".[dev]"`), `uvicorn api.main:app --reload`, `cd web && npm install && npm run dev`. Also list `streamlit run streamlit_app.py` and `python -m src.cli "<brief>"`.
- **Architecture** — link to `docs/architecture.png` + 1 paragraph.
- **Design decisions** — link to `docs/DEFENSE.md`, brief teaser.
- **Tests** — `pytest -q`.

Copy-pasteable commands. No fluff.

### 4. `slides/` — 12–15 slides curated from DEFENSE.md

Outline:
1. Title + your name + the case study scope.
2. Problem framing (1 slide).
3. Architecture diagram (full slide).
4. LLM-vs-deterministic boundary (the most important slide; explains the design philosophy).
5–7. Design choice deep-dives: inventory_risk, benchmarks, bundling.
8. Tradeoffs accepted (table).
9. Agentic vs programmatic (the comparison table).
10. Demo screenshot — brief #1 (full happy path).
11. Demo screenshot — brief #6 (clarification loop).
12. Improvements roadmap (1/3/6 weeks).
13. Limitations & risks.
14. Q&A appendix (bullets covering the questions you anticipate).

Format: Markdown deck (e.g., Marp or Reveal.js) or a `.key`/`.pptx` — your call. Keep one idea per slide.

### 5. `src/cli.py`

Headless quickstart. Takes one positional arg (a brief string) and runs the brief through the graph end-to-end, printing the `Recommendation` as JSON. Useful for demos and as a smoke test that bypasses the UI.

```bash
python -m src.cli "Acme Shoes is a Retail advertiser in the US with $30K caring about CTR"
```

Should work after Stage 2 wires the graph; until then, return a stub.

## Verify

- `docs/DEFENSE.md` covers all 8 sections with substantive prose (not bullet-only).
- `docs/architecture.png` renders and is embedded in DEFENSE.md and README.
- `README.md` commands run as written.
- `slides/` contains 12–15 slides covering the outline above.
- `python -m src.cli "<brief>"` prints valid JSON (once Stage 2 is wired).

## Done when
- The defense doc could stand alone as the answer to a panel of skeptical interviewers.
- The deck is a curation, not a separate writing pass.
- The README is copy-pasteable.
- The CLI runs a brief end-to-end.
