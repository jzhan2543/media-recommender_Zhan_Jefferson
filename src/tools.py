"""Stage 0 tool signatures. Bodies are Stream A's responsibility.

These four function signatures are the contract between the LangGraph nodes
(Stream B) and the deterministic data layer (Stream A). Signatures are
read-only after Stage 0 — Stream A only fills bodies.
"""

from __future__ import annotations

from src.schemas import Candidate, Kpi, ProductBenchmark, Vertical


def compute_benchmark(product_id: str, vertical: Vertical) -> ProductBenchmark:
    """Pooled, volume-weighted benchmark for the (product, vertical) cell.

    ctr            = sum(clicks) / sum(impressions)
    in_view_rate   = sum(viewable_impressions) / sum(impressions)
    total_impressions_pool = sum(impressions)
    """
    raise NotImplementedError("Stream A")


def estimate_impressions(budget_usd: float, cpm: float) -> int:
    """Return int(budget_usd / cpm * 1000)."""
    raise NotImplementedError("Stream A")


def check_inventory(
    product_id: str, vertical: Vertical, geo: str
) -> tuple[int, float]:
    """Return (available_imps, inventory_risk) for the cell.

    `inventory_risk` is a 0-1 confidence score (higher = more confident).
    Viability math (risk_adjusted_imps, viable, rejection_reason) lives in
    `rank_and_select`, not here.
    """
    raise NotImplementedError("Stream A")


def rank_and_select(
    candidates: list[Candidate],
    kpi: Kpi,
    required_imps: int,
) -> tuple[list[Candidate], list[Candidate]]:
    """Filter, sort, and (if needed) bundle the candidates.

    Behavior:
      1. Compute `risk_adjusted_imps` and set `viable` per candidate.
      2. If any candidate is individually viable, return the single best by
         KPI as `selected` and the next N as `rejected` with reasons.
      3. Otherwise, assemble a bundle (<=3 KPI-ranked viable products) until
         cumulative risk_adjusted_imps >= required_imps. Surface
         "bundled_for_scale" via the caller's flag list.
      4. If no bundle can clear the gap, return the closest attempt as
         `selected` and add a rejection_reason explaining the shortfall.

    Returns: (selected, rejected).
    """
    raise NotImplementedError("Stream A")
