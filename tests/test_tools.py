"""Stream A unit tests — pure pandas, no LLM, no mocks.

For each of the 7 sample briefs we hardcode the parsed `ClientBrief` (the
LLM never runs in this test module) and assert that the four tools produce
sensible values. Also includes three targeted edge-case tests for the
ranking algorithm.
"""

from __future__ import annotations

import math
from typing import get_args

import pytest

from src.data_loader import all_product_ids, get_inventory_forecaster, get_product
from src.schemas import Candidate, ClientBrief, Geo, ProductBenchmark, Vertical
from src.tools import (
    check_inventory,
    compute_benchmark,
    estimate_impressions,
    rank_and_select,
)

# Hardcoded parsed briefs. Briefs 6 and 7 have intentionally-None fields per
# spec — full pipeline tests skip them; per-tool tests still cover what they
# can.
BRIEFS: list[ClientBrief] = [
    ClientBrief(
        advertiser="Acme Shoes",
        vertical="Retail",
        primary_kpi="ctr",
        geo="US",
        budget_usd=30000,
    ),
    ClientBrief(
        advertiser="Burger Bazaar",
        vertical="QSR",
        primary_kpi="in_view_rate",
        geo="US",
        budget_usd=15000,
        impression_goal=800000,
    ),
    ClientBrief(
        advertiser="CineVerse",
        vertical="Entertainment",
        primary_kpi="ctr",
        geo="EMEA",
        budget_usd=40000,
    ),
    ClientBrief(
        advertiser="Stellar Bank",
        vertical="Finance",
        primary_kpi="ctr",
        geo="US",
        budget_usd=20000,
        impression_goal=800000,
    ),
    ClientBrief(
        advertiser="Wanderlust Air",
        vertical="Travel",
        primary_kpi="in_view_rate",
        geo="APAC",
        budget_usd=18000,
        impression_goal=850000,
    ),
    # Brief #6 — missing vertical
    ClientBrief(
        advertiser=None,
        vertical=None,
        primary_kpi="in_view_rate",
        geo="US",
        budget_usd=25000,
    ),
    # Brief #7 — missing primary_kpi
    ClientBrief(
        advertiser=None,
        vertical="Finance",
        primary_kpi=None,
        geo="EMEA",
        budget_usd=25000,
    ),
]

COMPLETE_BRIEFS = [b for b in BRIEFS if b.is_complete()]
ALL_VERTICALS: tuple[str, ...] = get_args(Vertical)
ALL_GEOS: tuple[str, ...] = get_args(Geo)


# ----------------- compute_benchmark -----------------


@pytest.mark.parametrize("product_id", all_product_ids())
@pytest.mark.parametrize("vertical", ALL_VERTICALS)
def test_compute_benchmark_finite_and_in_range(product_id: str, vertical: str):
    bench = compute_benchmark(product_id, vertical)
    assert isinstance(bench, ProductBenchmark)
    assert bench.product_id == product_id
    assert math.isfinite(bench.ctr)
    assert math.isfinite(bench.in_view_rate)
    # All real (product, vertical) cells have non-zero clicks and views.
    assert 0.0 < bench.ctr < 1.0
    assert 0.0 < bench.in_view_rate < 1.0
    assert bench.total_impressions_pool > 0


# ----------------- estimate_impressions -----------------


@pytest.mark.parametrize(
    "brief", [b for b in BRIEFS if b.budget_usd is not None], ids=lambda b: f"brief_{BRIEFS.index(b)+1}"
)
def test_estimate_impressions_positive_per_brief(brief: ClientBrief):
    for pid in all_product_ids():
        cpm = float(get_product(pid)["cpm"])
        est = estimate_impressions(brief.budget_usd, cpm)
        assert est > 0
        assert est == int(brief.budget_usd / cpm * 1000)


# ----------------- check_inventory -----------------


@pytest.mark.parametrize("product_id", all_product_ids())
@pytest.mark.parametrize("vertical", ALL_VERTICALS)
@pytest.mark.parametrize("geo", ALL_GEOS)
def test_check_inventory_finite(product_id: str, vertical: str, geo: str):
    avail, risk = check_inventory(product_id, vertical, geo)
    assert avail > 0
    assert 0.0 < risk <= 1.0


def test_check_inventory_full_coverage():
    """Sanity: the forecaster has every (product, vertical, geo) cell."""
    df = get_inventory_forecaster()
    expected = len(all_product_ids()) * len(ALL_VERTICALS) * len(ALL_GEOS)
    assert len(df) == expected


# ----------------- rank_and_select for the 5 complete briefs -----------------


def _candidate_for(brief: ClientBrief, product_id: str) -> Candidate:
    """Build a raw Candidate; rank_and_select fills derived fields."""
    p = get_product(product_id)
    bench = compute_benchmark(product_id, brief.vertical)
    est = estimate_impressions(brief.budget_usd, float(p["cpm"]))
    avail, risk = check_inventory(product_id, brief.vertical, brief.geo)
    return Candidate(
        product_id=product_id,
        product_name=p["product_name"],
        cpm=float(p["cpm"]),
        benchmark=bench,
        estimated_impressions=est,
        available_imps=avail,
        inventory_risk=risk,
        # Placeholders — rank_and_select overwrites these.
        risk_adjusted_imps=0,
        required_imps=0,
        viable=False,
    )


def _required_imps_for(brief: ClientBrief) -> int:
    """Mimic the graph's `required_imps` computation.

    max(impression_goal or 0, estimated-at-median-cpm). The real graph node
    (Stream B) owns this formula; we approximate it here so the rank tests
    exercise a realistic target.
    """
    cpms = sorted(float(get_product(p)["cpm"]) for p in all_product_ids())
    median_cpm = cpms[len(cpms) // 2]
    estimated = int(brief.budget_usd / median_cpm * 1000)
    return max(brief.impression_goal or 0, estimated)


@pytest.mark.parametrize("brief", COMPLETE_BRIEFS, ids=lambda b: b.advertiser)
def test_rank_and_select_complete_briefs(brief: ClientBrief):
    candidates = [_candidate_for(brief, pid) for pid in all_product_ids()]
    required = _required_imps_for(brief)
    selected, rejected = rank_and_select(candidates, brief.primary_kpi, required)

    total_products = len(all_product_ids())

    # No nonsense: imps non-negative, derived fields populated consistently.
    for c in selected + rejected:
        assert c.risk_adjusted_imps >= 0
        assert c.required_imps == required
        # KPI on the benchmark is a real rate in (0, 1).
        kpi_value = getattr(c.benchmark, brief.primary_kpi)
        assert 0.0 < kpi_value < 1.0

    # Total accounted for.
    assert len(selected) + len(rejected) == total_products

    # Exactly one of three cases must hold.
    if len(selected) == 1:
        # Case 1: a viable single pick. Its risk_adj >= required.
        assert selected[0].viable
        assert selected[0].risk_adjusted_imps >= required
    elif len(selected) >= 2:
        # Case 2: bundle that clears scale, up to 3.
        assert len(selected) <= 3
        assert sum(c.risk_adjusted_imps for c in selected) >= required
    else:
        # Case 3: nothing cleared scale.
        assert selected == []
        assert len(rejected) == total_products
        for c in rejected:
            assert c.rejection_reason is not None
            assert "short" in c.rejection_reason


# ----------------- targeted edge cases -----------------


def _fixture_benchmark(
    ctr: float, in_view_rate: float, pool: int = 1_000_000
) -> ProductBenchmark:
    return ProductBenchmark(
        product_id="FX", ctr=ctr, in_view_rate=in_view_rate, total_impressions_pool=pool
    )


def _fixture_candidate(
    pid: str,
    avail: int,
    risk: float,
    ctr: float = 0.005,
    in_view_rate: float = 0.7,
    cpm: float = 10.0,
) -> Candidate:
    return Candidate(
        product_id=pid,
        product_name=f"Product {pid}",
        cpm=cpm,
        benchmark=_fixture_benchmark(ctr, in_view_rate),
        estimated_impressions=1_000_000,
        available_imps=avail,
        inventory_risk=risk,
        risk_adjusted_imps=0,
        required_imps=0,
        viable=False,
    )


def test_same_kpi_better_risk_wins():
    """Two products with identical KPI but different inventory_risk —
    the higher-risk (= more confident) one wins (A2)."""
    high_risk = _fixture_candidate("P_HIGH", avail=1_000_000, risk=0.95, ctr=0.01)
    low_risk = _fixture_candidate("P_LOW", avail=1_000_000, risk=0.70, ctr=0.01)
    # Both individually viable: 950K and 700K vs required 500K.
    selected, rejected = rank_and_select(
        [low_risk, high_risk], "ctr", required_imps=500_000
    )
    assert len(selected) == 1
    assert selected[0].product_id == "P_HIGH"
    assert any(r.product_id == "P_LOW" for r in rejected)


def test_required_just_above_best_triggers_bundle():
    """No candidate individually viable, but top-N bundle is — Case 2."""
    # Each risk-adjusted = 700K * 0.9 = 630K; required = 1M.
    # No single clears; a+b (1.26M) does.
    a = _fixture_candidate("PA", avail=700_000, risk=0.9, ctr=0.012)
    b = _fixture_candidate("PB", avail=700_000, risk=0.9, ctr=0.010)
    c = _fixture_candidate("PC", avail=700_000, risk=0.9, ctr=0.008)
    selected, rejected = rank_and_select([c, b, a], "ctr", required_imps=1_000_000)
    assert len(selected) in {2, 3}
    assert sum(x.risk_adjusted_imps for x in selected) >= 1_000_000
    # Top by CTR.
    assert selected[0].product_id == "PA"
    assert selected[1].product_id == "PB"
    if len(selected) == 2:
        assert any(r.product_id == "PC" for r in rejected)


def test_required_above_sum_returns_empty_selected_all_rejected():
    """Even bundling can't clear it — Case 3 (A1)."""
    a = _fixture_candidate("PA", avail=100_000, risk=0.9, ctr=0.012)  # 90K risk-adj
    b = _fixture_candidate("PB", avail=100_000, risk=0.9, ctr=0.010)
    c = _fixture_candidate("PC", avail=100_000, risk=0.9, ctr=0.008)
    # Required 10M vs sum of risk-adj = 270K.
    selected, rejected = rank_and_select([a, b, c], "ctr", required_imps=10_000_000)
    assert selected == []
    assert len(rejected) == 3
    for r in rejected:
        assert r.rejection_reason is not None
        assert "short" in r.rejection_reason
        assert r.required_imps == 10_000_000
        assert r.viable is False


def test_check_inventory_raises_on_unknown_cell():
    """A7 — fail-fast on bogus inventory lookups."""
    with pytest.raises(KeyError):
        check_inventory("P999", "Retail", "US")


def test_get_product_raises_on_unknown_id():
    """A7 — same posture in data_loader."""
    with pytest.raises(KeyError):
        get_product("P999")
