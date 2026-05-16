"""Module-level singletons over the three CSV data sources.

Loaded eagerly at import — failures surface immediately rather than on first call.
All paths resolve relative to the project root (parents[1] of this file's
location), so the loader stays robust to the caller's CWD.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

# DEFENSE-DOC-NOTE A3: Eager module-level CSV loading (not @cache-on-getter).
# "Cached at import" per the Stream A brief. Failure modes (missing CSV, bad
# encoding) surface at import, not at first ranking call — the right tradeoff
# for a single-process demo where data is required for any operation.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]

_CAMPAIGN_HISTORY: pd.DataFrame = pd.read_csv(_PROJECT_ROOT / "campaign_history.csv")
_PRODUCT_CATALOG: pd.DataFrame = pd.read_csv(_PROJECT_ROOT / "product_catalog.csv")
_INVENTORY_FORECASTER: pd.DataFrame = pd.read_csv(_PROJECT_ROOT / "inventory_forecaster.csv")


def get_campaign_history() -> pd.DataFrame:
    return _CAMPAIGN_HISTORY


def get_product_catalog() -> pd.DataFrame:
    return _PRODUCT_CATALOG


def get_inventory_forecaster() -> pd.DataFrame:
    return _INVENTORY_FORECASTER


def get_product(product_id: str) -> dict:
    """Return the catalog row for `product_id` as a dict.

    Raises KeyError on miss (DEFENSE-DOC-NOTE A7 — fail-fast on bad ids).
    """
    rows = _PRODUCT_CATALOG[_PRODUCT_CATALOG["product_id"] == product_id]
    if rows.empty:
        raise KeyError(f"Unknown product_id: {product_id}")
    return rows.iloc[0].to_dict()


def all_product_ids() -> list[str]:
    return _PRODUCT_CATALOG["product_id"].tolist()
