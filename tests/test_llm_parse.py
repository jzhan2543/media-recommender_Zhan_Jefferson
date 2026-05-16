"""Golden tests for parse_brief over the 7 sample client briefs.

Live LLM calls. Skipped automatically when ANTHROPIC_API_KEY is unset so a
CI run without secrets passes cleanly. Run locally with:

    ANTHROPIC_API_KEY=... pytest tests/test_llm_parse.py -q

The fixture parses all 7 briefs once at module scope; per-brief tests then
make their assertions against the cached parse. Total cost per run: one
Sonnet 4.6 tool-use call per brief, with prompt caching on the system
block so calls 2-7 hit cache.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.llm.parse_brief import parse_brief
from src.schemas import ClientBrief

pytestmark = pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set; skipping live LLM tests",
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRIEFS_PATH = PROJECT_ROOT / "client_briefs.json"


@pytest.fixture(scope="module")
def briefs() -> list[str]:
    return json.loads(BRIEFS_PATH.read_text())


@pytest.fixture(scope="module")
def parsed(briefs: list[str]) -> list[ClientBrief]:
    return [parse_brief(text) for text in briefs]


def test_brief_1_acme_shoes(parsed: list[ClientBrief]) -> None:
    b = parsed[0]
    assert b.advertiser == "Acme Shoes"
    assert b.vertical == "Retail"
    assert b.geo == "US"
    assert b.primary_kpi == "ctr"
    assert b.budget_usd == 30000.0
    assert b.impression_goal is None
    assert b.is_complete()


def test_brief_2_burger_bazaar(parsed: list[ClientBrief]) -> None:
    b = parsed[1]
    assert b.advertiser == "Burger Bazaar"
    assert b.vertical == "QSR"
    assert b.geo == "US"
    assert b.primary_kpi == "in_view_rate"
    assert b.budget_usd == 15000.0
    assert b.impression_goal == 800000
    assert b.is_complete()


def test_brief_3_cineverse(parsed: list[ClientBrief]) -> None:
    b = parsed[2]
    assert b.advertiser == "CineVerse"
    assert b.vertical == "Entertainment"
    assert b.geo == "EMEA"
    assert b.primary_kpi == "ctr"
    assert b.budget_usd == 40000.0
    assert b.is_complete()


def test_brief_4_stellar_bank(parsed: list[ClientBrief]) -> None:
    b = parsed[3]
    assert b.advertiser == "Stellar Bank"
    assert b.vertical == "Finance"
    assert b.geo == "US"
    assert b.primary_kpi == "ctr"
    assert b.budget_usd == 20000.0
    assert b.impression_goal == 800000
    assert b.is_complete()


def test_brief_5_wanderlust_air(parsed: list[ClientBrief]) -> None:
    b = parsed[4]
    assert b.advertiser == "Wanderlust Air"
    assert b.vertical == "Travel"
    assert b.geo == "APAC"
    assert b.primary_kpi == "in_view_rate"
    assert b.budget_usd == 18000.0
    assert b.impression_goal == 850000
    assert b.is_complete()


def test_brief_6_mobile_app_missing_vertical(parsed: list[ClientBrief]) -> None:
    b = parsed[5]
    assert b.vertical is None
    assert b.geo == "US"
    assert b.primary_kpi == "in_view_rate"
    assert b.budget_usd == 25000.0
    assert b.missing_required() == ["vertical"]
    # "A new mobile app" is a descriptor, not an advertiser name.
    assert b.advertiser is None


def test_brief_7_finance_brand_missing_kpi(parsed: list[ClientBrief]) -> None:
    b = parsed[6]
    assert b.vertical == "Finance"
    assert b.geo == "EMEA"
    assert b.primary_kpi is None
    assert b.budget_usd == 25000.0
    assert b.missing_required() == ["primary_kpi"]
    # "A Finance brand" is a descriptor, not an advertiser name.
    assert b.advertiser is None
