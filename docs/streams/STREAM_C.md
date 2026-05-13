# Stream C — Claude API integration (prompts + structured outputs)

You're working in parallel with 4 other Claude Code sessions on the Kargo case study. Branch from `main` after Stage 0 has landed.

## Read first
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md`
2. `docs/CONTEXT.md`
3. `src/schemas.py` (READ-ONLY)

## You own
- `src/llm/parse_brief.py`
- `src/llm/ask_followup.py`
- `src/llm/compose.py`
- `prompts/parse_brief.md`
- `prompts/ask_followup.md`
- `prompts/compose.md`
- `tests/test_llm_parse.py`

You must NOT touch: `src/data_loader.py`, `src/tools.py`, `src/state.py`, `src/graph.py`, `api/main.py`, `web/*`, `docs/*`, `slides/*`.

## Models (loaded from env, defaults below)

- `parse_brief`: `claude-sonnet-4-6` (tool-use)
- `ask_followup`: `claude-haiku-4-5-20251001` (cheap, fast)
- `compose`: `claude-sonnet-4-6`

Use `os.environ.get("CLAUDE_PARSE_MODEL", "claude-sonnet-4-6")` etc.

## Tasks

### 1. `src/llm/parse_brief.py`

```python
def parse_brief(text: str) -> ClientBrief: ...
```

Use Anthropic SDK tool-use. Define one tool `record_brief` whose `input_schema` mirrors `ClientBrief` (enums for vertical/geo/primary_kpi; optional fields for advertiser, impression_goal). Force `tool_choice={"type": "tool", "name": "record_brief"}`.

**Prompt caching:** make the system prompt + a static product-catalog snippet a single cached block (use `"cache_control": {"type": "ephemeral"}`).

Be lenient on missing fields (leave as null), strict on enum spelling. Handle synonyms in the prompt:
- "QSR" ↔ "quick service restaurant", "fast food"
- "in-view" ↔ "viewability" ↔ "viewable rate"
- "CTR" ↔ "click-through rate", "clicks"
- Map "in-view rate" / "viewability rate" → `in_view_rate`
- Map currency phrases like "$30,000" / "30k" → `budget_usd: 30000.0`
- Map "at least 800,000 impressions" → `impression_goal: 800000`

### 2. `src/llm/ask_followup.py`

```python
def ask_followup(missing: list[str]) -> str: ...
```

Given missing slot names (e.g., `["vertical"]`), return ONE short polite question. Examples:
- `["vertical"]` → "What vertical is the advertiser in — Retail, Finance, Travel, QSR, or Entertainment?"
- `["primary_kpi"]` → "Which KPI matters more — click-through rate or in-view rate?"
- `["vertical", "primary_kpi"]` → ask about both in one sentence.

Use Haiku. Keep token budget tight.

### 3. `src/llm/compose.py`

```python
def compose(rec: Recommendation) -> str: ...
```

Takes a `Recommendation` with `rationale = ""` and returns 3–5 sentences. Must include:
- The interpreted brief in one phrase ("a $30K Retail CTR play in the US").
- The pick (single product or bundle), its KPI value, and why it beat the alternatives.
- The top rejected alternative and the specific reason it lost.
- Any flags (`bundled_for_scale`, `low_inventory_confidence`) translated into natural language.

Use Sonnet. Output plain prose, no markdown headers.

### 4. `prompts/*.md`

One file per LLM call. Put the system prompt + any few-shot examples there. The Python files load them with `Path(__file__).resolve().parents[2] / "prompts" / "<name>.md"`. Comment each prompt with the rationale for its instructions (so Stream E can pull from it for DEFENSE.md).

### 5. `tests/test_llm_parse.py`

Golden tests on the 7 sample briefs. Skip in CI if `ANTHROPIC_API_KEY` is unset (use `pytest.mark.skipif`).

Assertions per brief:
- **#1 Acme Shoes (Retail/US/$30K/CTR):** all required slots filled correctly, `advertiser == "Acme Shoes"`, `impression_goal is None`.
- **#2 Burger Bazaar (QSR/US/$15K/in-view/≥800K):** all required + `impression_goal == 800000`.
- **#3 CineVerse (Entertainment/EMEA/$40K/CTR):** all required filled.
- **#4 Stellar Bank (Finance/US/$20K/CTR/≥800K):** all required + impression_goal.
- **#5 Wanderlust Air (Travel/APAC/$18K/in-view/≥850K):** all required + impression_goal.
- **#6 mobile app (US/$25K/in-view, no vertical):** `vertical is None`, all other required filled.
- **#7 Finance brand (Finance/EMEA/$25K, no KPI):** `primary_kpi is None`, all other required filled.

## Verify

```bash
ANTHROPIC_API_KEY=... pytest tests/test_llm_parse.py -q
```

## Done when
- `parse_brief` correctly extracts slots on all 7 briefs (manually run once and commit a fixtures file with expected outputs).
- `ask_followup` returns coherent one-liners for each missing-slot combination.
- `compose` produces a 3–5 sentence rationale that mentions the pick, KPI, top rejected, and any flags.
- Prompts committed under `prompts/` with rationale comments.
