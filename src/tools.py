"""Stage 0 tool signatures. Bodies are Stream A's responsibility.

These four function signatures are the contract between the LangGraph nodes
(Stream B) and the deterministic data layer (Stream A). Signatures are
read-only after Stage 0 — Stream A only fills bodies (and the Case 3
post-condition on `rank_and_select`'s docstring, which now matches the
implementation; see DEFENSE-DOC-NOTE A1).
"""

from __future__ import annotations

from src.data_loader import get_campaign_history, get_inventory_forecaster
from src.schemas import Candidate, Kpi, ProductBenchmark, Vertical


def compute_benchmark(product_id: str, vertical: Vertical) -> ProductBenchmark:
    """Pooled, volume-weighted benchmark for the (product, vertical) cell.

    ctr            = sum(clicks) / sum(impressions)
    in_view_rate   = sum(viewable_impressions) / sum(impressions)
    total_impressions_pool = sum(impressions)
    """
    df = get_campaign_history()
    cell = df[(df["product_id"] == product_id) & (df["vertical"] == vertical)]
    total_imp = int(cell["impressions"].sum())
    # DEFENSE-DOC-NOTE A6: defensive zero-pool guard. Current dataset has no
    # empty cells; if a refresh leaves one we return rates of 0.0 rather than
    # ZeroDivisionError — ranking naturally drops a zero-CTR/in-view product.
    if total_imp == 0:
        return ProductBenchmark(
            product_id=product_id, ctr=0.0, in_view_rate=0.0, total_impressions_pool=0
        )
    total_clk = int(cell["clicks"].sum())
    total_view = int(cell["viewable_impressions"].sum())
    return ProductBenchmark(
        product_id=product_id,
        ctr=total_clk / total_imp,
        in_view_rate=total_view / total_imp,
        total_impressions_pool=total_imp,
    )


def estimate_impressions(budget_usd: float, cpm: float) -> int:
    """Return int(budget_usd / cpm * 1000)."""
    return int(budget_usd / cpm * 1000)


def check_inventory(
    product_id: str, vertical: Vertical, geo: str
) -> tuple[int, float]:
    """Return (available_imps, inventory_risk) for the cell.

    `inventory_risk` is a 0-1 confidence score (higher = more confident).
    Viability math (risk_adjusted_imps, viable, rejection_reason) lives in
    `rank_and_select`, not here.

    Raises KeyError if the (product, vertical, geo) row is missing
    (DEFENSE-DOC-NOTE A7 — fail-fast on invalid cells).
    """
    df = get_inventory_forecaster()
    row = df[
        (df["product_id"] == product_id)
        & (df["vertical"] == vertical)
        & (df["geo"] == geo)
    ]
    if row.empty:
        raise KeyError(f"No inventory row for ({product_id}, {vertical}, {geo})")
    r = row.iloc[0]
    return int(r["available_imps"]), float(r["inventory_risk"])


def rank_and_select(
    candidates: list[Candidate],
    kpi: Kpi,
    required_imps: int,
) -> tuple[list[Candidate], list[Candidate]]:
    """Filter, sort, and (if needed) bundle the candidates.

    Behavior:
      1. Compute `risk_adjusted_imps = int(available_imps * inventory_risk)`
         and `viable = risk_adjusted_imps >= required_imps` per candidate.
      2. CASE 1 — if any candidate is individually viable, return the single
         best by KPI as `selected` and the rest as `rejected` with reasons
         ("viable but lower {kpi} than {best}" or "not viable (...)" ).
      3. CASE 2 — otherwise, assemble a bundle (<=3, sorted by KPI desc)
         greedily until cumulative `risk_adjusted_imps >= required_imps`.
         Return (bundle, rejected_with_bundled_for_scale_reason). The caller
         is expected to surface a "bundled_for_scale" flag on the
         Recommendation.
      4. CASE 3 — if even the top-3 bundle can't clear `required_imps`,
         return `([], all_candidates_as_rejected)` — empty selected, every
         product carrying a "insufficient inventory: ... falls X short" reason.
         (DEFENSE-DOC-NOTE A1: empty `selected` keeps the "viable pick" vs
         "no viable pick" boundary crisp for compose and UI; see inline
         comment at the Case 3 block.)

    Returns: (selected, rejected).
    """
    # 1. Enrich each candidate with derived viability fields.
    enriched: list[Candidate] = []
    for c in candidates:
        risk_adj = int(c.available_imps * c.inventory_risk)
        enriched.append(
            c.model_copy(
                update={
                    "risk_adjusted_imps": risk_adj,
                    # DEFENSE-DOC-NOTE A5: overwrite required_imps with the
                    # function parameter — the param is the contract.
                    "required_imps": required_imps,
                    "viable": risk_adj >= required_imps,
                }
            )
        )

    # 2. Sort by (KPI desc, inventory_risk desc).
    # DEFENSE-DOC-NOTE A2: tie-breaker is `inventory_risk`, not
    # `risk_adjusted_imps`. KPI ties get resolved by confidence directly;
    # mixing inventory size in would muddy the "better-risk wins" semantics.
    def kpi_val(c: Candidate) -> float:
        return getattr(c.benchmark, kpi)

    sorted_by_kpi = sorted(
        enriched, key=lambda c: (kpi_val(c), c.inventory_risk), reverse=True
    )

    # 3. CASE 1: at least one individually viable — pick the single best.
    viables = [c for c in sorted_by_kpi if c.viable]
    if viables:
        best = viables[0]
        rejected: list[Candidate] = []
        for c in sorted_by_kpi:
            if c.product_id == best.product_id:
                continue
            if c.viable:
                reason = f"viable but lower {kpi} than {best.product_id}"
            else:
                reason = (
                    f"not viable (risk-adjusted {c.risk_adjusted_imps:,} "
                    f"< required {required_imps:,})"
                )
            rejected.append(c.model_copy(update={"rejection_reason": reason}))
        return [best], rejected

    # 4. CASE 2: no single viable — try bundle (up to 3 by KPI desc).
    bundle: list[Candidate] = []
    cumulative = 0
    for c in sorted_by_kpi[:3]:
        bundle.append(c)
        cumulative += c.risk_adjusted_imps
        if cumulative >= required_imps:
            break

    if cumulative >= required_imps:
        bundle_ids = {c.product_id for c in bundle}
        rejected = [
            c.model_copy(
                update={
                    "rejection_reason": (
                        f"not in bundle (bundled_for_scale picked top "
                        f"{len(bundle)} by {kpi})"
                    )
                }
            )
            for c in sorted_by_kpi
            if c.product_id not in bundle_ids
        ]
        return bundle, rejected

    # 5. CASE 3: even top-3 bundle can't clear it.
    # DEFENSE-DOC-NOTE A1: return ([], all_rejected) — empty selected.
    # The data layer says "no viable pick exists"; compose softens that into
    # useful prose. Putting a non-viable "closest" pick in `selected` would
    # mix "we picked this" with "this is the least-bad failure" and force
    # compose / UI to infer which case they're in from text. See plan §2.
    top3_total = sum(c.risk_adjusted_imps for c in sorted_by_kpi[:3])
    shortfall = max(0, required_imps - top3_total)
    all_rejected = [
        c.model_copy(
            update={
                "rejection_reason": (
                    f"insufficient inventory: even top-3 bundle "
                    f"({top3_total:,}) falls {shortfall:,} short of {required_imps:,}"
                )
            }
        )
        for c in sorted_by_kpi
    ]
    return [], all_rejected
