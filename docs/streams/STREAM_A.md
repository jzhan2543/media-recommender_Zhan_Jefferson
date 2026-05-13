# Stream A — Tools / data layer (pandas, no LLM)

You're working in parallel with 4 other Claude Code sessions on the Kargo case study. Branch from `main` after Stage 0 has landed.

## Read first (in order)
1. `~/.claude/plans/take-a-look-at-valiant-stardust.md`
2. `docs/CONTEXT.md`
3. `src/schemas.py` and `src/tools.py` (signatures — these are READ-ONLY)

## You own (and only these)
- `src/data_loader.py`
- `src/tools.py` (implement bodies; do NOT change signatures)
- `tests/test_tools.py`

You must NOT touch: `src/state.py`, `src/graph.py`, `src/llm/*`, `api/main.py`, `web/*`, `docs/*`, `slides/*`, `prompts/*`.

## Tasks

### 1. `src/data_loader.py`
Module-level singletons (cached at import) loading the three CSVs into pandas DataFrames from the project root. Provide:

```python
def get_campaign_history() -> pd.DataFrame: ...
def get_product_catalog() -> pd.DataFrame: ...
def get_inventory_forecaster() -> pd.DataFrame: ...
def get_product(product_id: str) -> dict:  # row from catalog as dict
    ...
def all_product_ids() -> list[str]:
    ...
```

Read files from `Path(__file__).resolve().parents[1]` to stay robust to CWD.

### 2. `src/tools.py` (bodies)

- `compute_benchmark(product_id, vertical)`:
  - Filter campaign_history by (product_id, vertical).
  - Pool: `total_impressions = sum(impressions)`, `ctr = sum(clicks) / total_impressions`, `in_view_rate = sum(viewable_impressions) / total_impressions`.
  - Volume-weighted, not row-averaged. Return `ProductBenchmark`.

- `estimate_impressions(budget_usd, cpm)`:
  - `return int(budget_usd / cpm * 1000)`.

- `check_inventory(product_id, vertical, geo)`:
  - Lookup (product_id, vertical, geo) in inventory_forecaster.
  - Return raw `(available_imps, inventory_risk)`. No viability math here.

- `rank_and_select(candidates, kpi, required_imps)`:
  - Compute each candidate's `risk_adjusted_imps = int(available_imps * inventory_risk)` and `viable = risk_adjusted_imps >= required_imps`.
  - **Case 1 — any individually viable:** pick the single best by KPI (DESC on `benchmark.ctr` or `benchmark.in_view_rate`). Return `([best], top_N_rejected)`. Populate `rejection_reason` on the rejected ones (e.g., "lower CTR than {best.product_id}" or "viable but lower KPI").
  - **Case 2 — none individually viable, bundle clears it:** sort viable-after-bundling candidates by KPI DESC and greedily add until `sum(risk_adjusted_imps) >= required_imps`, up to 3. Return `(bundle, rejected)`. Add `bundled_for_scale` semantics in the rejection_reason for those not in the bundle.
  - **Case 3 — even bundling can't clear it:** return `([], all_candidates_as_rejected_with_shortfall_reason)`. The compose node will explain the gap.

### 3. `tests/test_tools.py`

Parametrized pytest cases. For each of the 7 sample briefs, hardcode the parsed `ClientBrief` (DO NOT call the LLM here) and assert:
- `compute_benchmark` returns finite floats in [0, 1] for ctr and in_view_rate.
- `estimate_impressions(budget, cpm)` produces sensible numbers.
- `check_inventory` returns `(available_imps > 0, 0 < inventory_risk <= 1)`.
- `rank_and_select` for each brief: at least one viable product or a sensible bundle; no nonsense like negative impressions.

Add a few targeted tests:
- Two products with same KPI but different inventory_risk — the better-risk one wins.
- Required_imps just above the best single product's risk_adjusted_imps — bundling kicks in.
- Required_imps above the sum of all products — Case 3 (empty selected, populated rejected).

## Verify

```bash
pytest tests/test_tools.py -q
```

All tests pass. No mocks needed (this layer is pure pandas).

## Done when
- The four tools return real values for hardcoded versions of all 7 sample briefs.
- All `tests/test_tools.py` cases pass.
- `python -c "from src.tools import compute_benchmark; print(compute_benchmark('P001', 'Retail'))"` prints a non-stub `ProductBenchmark`.
