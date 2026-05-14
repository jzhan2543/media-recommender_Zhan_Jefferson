"""Routing tests for src.graph.

Every dependency (Stream A tools, Stream C LLMs) is mocked. The tests assert
that the LangGraph routes correctly through nodes, halts after ask_followup
when the brief is incomplete, and reaches compose_rationale otherwise.

Real benchmark math, real LLM calls, and real pandas access live in Streams A
and C; this layer only tests orchestration.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.graph import build_graph
from src.schemas import Candidate, ClientBrief, ProductBenchmark
from src.state import new_state, with_user_message


SAMPLE_BRIEFS_RAW = [
    # 1
    "Acme Shoes is a Retail advertiser running in the US with a $30,000 budget. They care most about click-through rate and do not have a hard impression goal.",
    # 2
    "Burger Bazaar is a QSR advertiser running in the US with a $15,000 budget. They care most about in-view rate and want at least 800,000 impressions.",
    # 3
    "CineVerse is an Entertainment advertiser running in EMEA with a $40,000 budget. They care most about click-through rate and want a straightforward recommendation.",
    # 4
    "Stellar Bank is a Finance advertiser running in the US with a $20,000 budget. They care most about click-through rate and want at least 800,000 impressions.",
    # 5
    "Wanderlust Air is a Travel advertiser running in APAC with an $18,000 budget. They care most about in-view rate and want at least 850,000 impressions.",
    # 6 — missing vertical
    "A new mobile app wants efficient awareness in the US with a $25,000 budget and strong in-view performance, but they have not provided their vertical.",
    # 7 — missing primary_kpi
    "A Finance brand wants a recommendation for EMEA with a $25,000 budget, but they have not said whether they care more about click-through rate or in-view rate.",
]

PARSED_BRIEFS: list[ClientBrief] = [
    ClientBrief(
        advertiser="Acme Shoes",
        vertical="Retail",
        primary_kpi="ctr",
        geo="US",
        budget_usd=30000.0,
    ),
    ClientBrief(
        advertiser="Burger Bazaar",
        vertical="QSR",
        primary_kpi="in_view_rate",
        geo="US",
        budget_usd=15000.0,
        impression_goal=800_000,
    ),
    ClientBrief(
        advertiser="CineVerse",
        vertical="Entertainment",
        primary_kpi="ctr",
        geo="EMEA",
        budget_usd=40000.0,
    ),
    ClientBrief(
        advertiser="Stellar Bank",
        vertical="Finance",
        primary_kpi="ctr",
        geo="US",
        budget_usd=20000.0,
        impression_goal=800_000,
    ),
    ClientBrief(
        advertiser="Wanderlust Air",
        vertical="Travel",
        primary_kpi="in_view_rate",
        geo="APAC",
        budget_usd=18000.0,
        impression_goal=850_000,
    ),
    # 6 — vertical None
    ClientBrief(
        advertiser=None,
        vertical=None,
        primary_kpi="in_view_rate",
        geo="US",
        budget_usd=25000.0,
    ),
    # 7 — primary_kpi None
    ClientBrief(
        advertiser=None,
        vertical="Finance",
        primary_kpi=None,
        geo="EMEA",
        budget_usd=25000.0,
    ),
]

FAKE_CATALOG = [
    {"product_id": "P001", "product_name": "Display Plus", "cpm": 12.0},
    {"product_id": "P002", "product_name": "Video Spotlight", "cpm": 18.0},
    {"product_id": "P003", "product_name": "Native Reach", "cpm": 9.0},
]


def _fake_compute_benchmark(product_id: str, vertical: str) -> ProductBenchmark:
    return ProductBenchmark(
        product_id=product_id,
        ctr=0.005,
        in_view_rate=0.72,
        total_impressions_pool=4_000_000,
    )


def _fake_estimate_impressions(budget: float, cpm: float) -> int:
    return int(budget / cpm * 1000)


def _fake_check_inventory(product_id, vertical, geo):
    # Plenty of inventory so the per-candidate viability passes.
    return (2_500_000, 0.9)


def _fake_rank_and_select(candidates, kpi, required_imps):
    """Trivial mock: first candidate is selected; others rejected.

    Sets risk_adjusted_imps and viable on each so the Candidate model stays
    consistent with what real rank_and_select would return.
    """
    selected = [
        c.model_copy(
            update={
                "risk_adjusted_imps": int(c.available_imps * c.inventory_risk),
                "viable": True,
            }
        )
        for c in candidates[:1]
    ]
    rejected = [
        c.model_copy(
            update={
                "risk_adjusted_imps": int(c.available_imps * c.inventory_risk),
                "viable": False,
                "rejection_reason": f"Lower {kpi}",
            }
        )
        for c in candidates[1:]
    ]
    return selected, rejected


@pytest.fixture
def graph():
    return build_graph()


def _initial_state(message: str) -> dict:
    return with_user_message(new_state("test-session"), message)


def _patch_full_path(parsed: ClientBrief, rationale: str = "Mocked rationale."):
    """Context-manager bundle for the happy-path tools + LLMs.

    Each call returns a fresh stack so tests can layer differing parse_brief
    return values on separate invocations.
    """
    return [
        patch("src.llm.parse_brief.parse_brief", return_value=parsed),
        patch("src.llm.ask_followup.ask_followup", return_value="Mocked followup."),
        patch("src.llm.compose.compose", return_value=rationale),
        patch("src.tools.compute_benchmark", side_effect=_fake_compute_benchmark),
        patch("src.tools.estimate_impressions", side_effect=_fake_estimate_impressions),
        patch("src.tools.check_inventory", side_effect=_fake_check_inventory),
        patch("src.tools.rank_and_select", side_effect=_fake_rank_and_select),
        patch("src.graph._load_catalog", return_value=FAKE_CATALOG),
    ]


def _enter_all(stack):
    return [cm.__enter__() for cm in stack]


def _exit_all(stack):
    for cm in reversed(stack):
        cm.__exit__(None, None, None)


@pytest.mark.parametrize("idx", [0, 1, 2, 3, 4])
def test_complete_brief_reaches_compose(graph, idx):
    """Briefs #1–#5: graph reaches compose_rationale in one pass; no ask_followup."""
    initial = _initial_state(SAMPLE_BRIEFS_RAW[idx])
    stack = _patch_full_path(PARSED_BRIEFS[idx])
    mocks = _enter_all(stack)
    try:
        # mocks order matches _patch_full_path order
        parse_mock, ask_mock, compose_mock, *_ = mocks
        final = graph.invoke(initial)
    finally:
        _exit_all(stack)

    rec = final["recommendation"]
    assert rec is not None, f"Brief #{idx + 1}: expected a recommendation"
    assert rec.rationale == "Mocked rationale."
    assert final["awaiting_user"] is False
    assert ask_mock.call_count == 0, f"Brief #{idx + 1} should not ask for clarification"
    assert compose_mock.call_count == 1
    # Final message in the transcript should be the rationale.
    assistant_msgs = [m for m in final["messages"] if m["role"] == "assistant"]
    assert assistant_msgs, "Expected at least one assistant message"
    assert assistant_msgs[-1]["content"] == "Mocked rationale."
    # The interpreted brief on the recommendation matches what parse returned.
    assert rec.interpreted_brief.model_dump() == PARSED_BRIEFS[idx].model_dump()


def test_missing_vertical_halts_then_resumes(graph):
    """Brief #6: first invocation halts at ask_followup; second invocation reaches compose."""
    initial = _initial_state(SAMPLE_BRIEFS_RAW[5])

    # ---- first invocation: vertical is missing, expect halt at ask_followup ----
    with (
        patch("src.llm.parse_brief.parse_brief", return_value=PARSED_BRIEFS[5]) as parse_mock_1,
        patch(
            "src.llm.ask_followup.ask_followup",
            return_value="What vertical is the advertiser in — Retail, Finance, Travel, QSR, or Entertainment?",
        ) as ask_mock_1,
        patch("src.llm.compose.compose") as compose_mock_1,
        patch("src.tools.compute_benchmark") as bench_mock_1,
        patch("src.tools.estimate_impressions"),
        patch("src.tools.check_inventory"),
        patch("src.tools.rank_and_select"),
        patch("src.graph._load_catalog", return_value=FAKE_CATALOG),
    ):
        after_first = graph.invoke(initial)

    assert after_first["awaiting_user"] is True
    assert after_first["recommendation"] is None
    assert parse_mock_1.call_count == 1
    assert ask_mock_1.call_count == 1
    assert ask_mock_1.call_args.args[0] == ["vertical"]
    assert compose_mock_1.call_count == 0
    assert bench_mock_1.call_count == 0

    assistant_msgs = [m for m in after_first["messages"] if m["role"] == "assistant"]
    assert assistant_msgs, "Expected an assistant clarification message"
    assert "vertical" in assistant_msgs[-1]["content"].lower()

    # ---- second invocation: user replies "Retail"; expect full path to compose ----
    reply_state = with_user_message(after_first, "Retail")
    parsed_reply = ClientBrief(vertical="Retail")  # only the missing field filled

    stack = _patch_full_path(parsed_reply, rationale="Brief #6 done.")
    mocks = _enter_all(stack)
    try:
        parse_mock_2, ask_mock_2, compose_mock_2, *_ = mocks
        final = graph.invoke(reply_state)
    finally:
        _exit_all(stack)

    assert final["recommendation"] is not None
    assert final["recommendation"].rationale == "Brief #6 done."
    assert ask_mock_2.call_count == 0, "Should not re-ask once vertical is provided"
    assert compose_mock_2.call_count == 1
    # Merge preserved the previously-parsed fields.
    merged = final["brief"]
    assert merged.vertical == "Retail"
    assert merged.geo == "US"
    assert merged.budget_usd == 25000.0
    assert merged.primary_kpi == "in_view_rate"


def test_missing_kpi_halts_then_resumes(graph):
    """Brief #7: first invocation halts at ask_followup; second invocation reaches compose."""
    initial = _initial_state(SAMPLE_BRIEFS_RAW[6])

    with (
        patch("src.llm.parse_brief.parse_brief", return_value=PARSED_BRIEFS[6]) as parse_mock_1,
        patch(
            "src.llm.ask_followup.ask_followup",
            return_value="Which KPI matters most — click-through rate or in-view rate?",
        ) as ask_mock_1,
        patch("src.llm.compose.compose") as compose_mock_1,
        patch("src.tools.compute_benchmark") as bench_mock_1,
        patch("src.tools.estimate_impressions"),
        patch("src.tools.check_inventory"),
        patch("src.tools.rank_and_select"),
        patch("src.graph._load_catalog", return_value=FAKE_CATALOG),
    ):
        after_first = graph.invoke(initial)

    assert after_first["awaiting_user"] is True
    assert after_first["recommendation"] is None
    assert parse_mock_1.call_count == 1
    assert ask_mock_1.call_args.args[0] == ["primary_kpi"]
    assert compose_mock_1.call_count == 0
    assert bench_mock_1.call_count == 0

    # ---- second invocation: user clarifies KPI ----
    reply_state = with_user_message(after_first, "I care most about click-through rate.")
    parsed_reply = ClientBrief(primary_kpi="ctr")

    stack = _patch_full_path(parsed_reply, rationale="Brief #7 done.")
    mocks = _enter_all(stack)
    try:
        parse_mock_2, ask_mock_2, compose_mock_2, *_ = mocks
        final = graph.invoke(reply_state)
    finally:
        _exit_all(stack)

    assert final["recommendation"] is not None
    assert final["recommendation"].rationale == "Brief #7 done."
    assert ask_mock_2.call_count == 0
    assert compose_mock_2.call_count == 1
    merged = final["brief"]
    assert merged.primary_kpi == "ctr"
    assert merged.vertical == "Finance"
    assert merged.geo == "EMEA"
    assert merged.budget_usd == 25000.0


def test_flags_bundled_for_scale(graph):
    """If rank_and_select returns >1 candidate, the bundled_for_scale flag is set."""
    initial = _initial_state(SAMPLE_BRIEFS_RAW[0])

    def _rank_bundle(candidates, kpi, required_imps):
        selected = [
            c.model_copy(
                update={
                    "risk_adjusted_imps": int(c.available_imps * c.inventory_risk),
                    "viable": True,
                }
            )
            for c in candidates[:2]
        ]
        rejected = [
            c.model_copy(
                update={
                    "risk_adjusted_imps": int(c.available_imps * c.inventory_risk),
                    "viable": False,
                    "rejection_reason": "Lower KPI",
                }
            )
            for c in candidates[2:]
        ]
        return selected, rejected

    with (
        patch("src.llm.parse_brief.parse_brief", return_value=PARSED_BRIEFS[0]),
        patch("src.llm.ask_followup.ask_followup"),
        patch("src.llm.compose.compose", return_value="Bundled."),
        patch("src.tools.compute_benchmark", side_effect=_fake_compute_benchmark),
        patch("src.tools.estimate_impressions", side_effect=_fake_estimate_impressions),
        patch("src.tools.check_inventory", side_effect=_fake_check_inventory),
        patch("src.tools.rank_and_select", side_effect=_rank_bundle),
        patch("src.graph._load_catalog", return_value=FAKE_CATALOG),
    ):
        final = graph.invoke(initial)

    assert "bundled_for_scale" in final["flags"]
    assert final["recommendation"].flags == final["flags"]


def test_flags_low_inventory_confidence(graph):
    """If any selected candidate has inventory_risk < 0.80, the flag is set."""
    initial = _initial_state(SAMPLE_BRIEFS_RAW[0])

    def _low_risk_inventory(product_id, vertical, geo):
        return (2_500_000, 0.55)

    with (
        patch("src.llm.parse_brief.parse_brief", return_value=PARSED_BRIEFS[0]),
        patch("src.llm.ask_followup.ask_followup"),
        patch("src.llm.compose.compose", return_value="Risky."),
        patch("src.tools.compute_benchmark", side_effect=_fake_compute_benchmark),
        patch("src.tools.estimate_impressions", side_effect=_fake_estimate_impressions),
        patch("src.tools.check_inventory", side_effect=_low_risk_inventory),
        patch("src.tools.rank_and_select", side_effect=_fake_rank_and_select),
        patch("src.graph._load_catalog", return_value=FAKE_CATALOG),
    ):
        final = graph.invoke(initial)

    assert "low_inventory_confidence" in final["flags"]
    assert "bundled_for_scale" not in final["flags"]


def test_parse_brief_merge_preserves_existing_fields():
    """Direct unit test on merge_brief via state helper — sanity check for the clarification loop."""
    from src.state import merge_brief

    existing = ClientBrief(geo="US", budget_usd=25000.0, primary_kpi="in_view_rate")
    incoming = ClientBrief(vertical="Retail")
    merged = merge_brief(existing, incoming)
    assert merged.vertical == "Retail"
    assert merged.geo == "US"
    assert merged.budget_usd == 25000.0
    assert merged.primary_kpi == "in_view_rate"


def test_build_graph_exposes_expected_nodes(graph):
    """Smoke check that all named nodes are present (catch typos in build_graph)."""
    nodes = set(graph.get_graph().nodes)
    assert {
        "parse_brief",
        "ask_followup",
        "compute_benchmarks",
        "estimate_impressions",
        "check_inventory",
        "rank_and_bundle",
        "compose_rationale",
    }.issubset(nodes)
