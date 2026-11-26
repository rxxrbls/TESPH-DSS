"""Dynamic historical sales forecasting — retrospective only.

Runs the same approved sku_forecasting pipeline for any historical cutoff
date within the confirmed sales coverage window (May 22, 2020 – April 24, 2026).

Results are cached by (dataset fingerprint, cutoff date) so repeated
selections are instantaneous. The official saved forecasts, Inventory Risk
assessments, Restock Recommendations, and MCA rankings are never touched.

No stock mapping is used for dynamic runs — the pipeline uses product_key
as the internal identifier (no fabricated inventory SKUs). This matches the
behaviour of utils/product_history_forecast.py for the per-product view.
"""
from __future__ import annotations

import hashlib
from datetime import date

import pandas as pd
import streamlit as st

# Historical coverage boundaries confirmed by the validated dataset.
HISTORICAL_COVERAGE_START = date(2020, 5, 22)
HISTORICAL_COVERAGE_END   = date(2026, 4, 24)   # Official April 24 2026 baseline
RETROSPECTIVE_CATEGORIES  = ("Kitchenware", "Toys", "Electronics & Accessories")

# Minimum trading days required before a cutoff is offered to the user.
# The pipeline needs ≥ 37 training periods (days) plus a 7-day holdout,
# so at least 44 days of history are needed for even one eligible SKU.
_MIN_DAYS_BEFORE_CUTOFF = 44


def eligible_cutoff_range(transactions: pd.DataFrame) -> tuple[date, date]:
    """Return (min_selectable, max_selectable) cutoff dates for the UI."""
    if not isinstance(transactions, pd.DataFrame) or transactions.empty:
        return HISTORICAL_COVERAGE_START, HISTORICAL_COVERAGE_END
    dates = pd.to_datetime(transactions.get("order_date", pd.Series(dtype="datetime64[ns]")), errors="coerce").dropna()
    if dates.empty:
        return HISTORICAL_COVERAGE_START, HISTORICAL_COVERAGE_END
    earliest = dates.min().date()
    # The earliest meaningful cutoff must leave at least _MIN_DAYS_BEFORE_CUTOFF days of history.
    min_cutoff = max(
        HISTORICAL_COVERAGE_START,
        earliest + pd.Timedelta(days=_MIN_DAYS_BEFORE_CUTOFF - 1),
    )
    max_cutoff = min(HISTORICAL_COVERAGE_END, dates.max().date())
    if min_cutoff > max_cutoff:
        min_cutoff = max_cutoff
    return min_cutoff, max_cutoff


def _tx_fingerprint(transactions: pd.DataFrame) -> str:
    """Stable hash of the transaction dataset — matches loading_cache.py style."""
    digest = hashlib.sha256(
        pd.util.hash_pandas_object(transactions, index=True).values.tobytes()
    ).hexdigest()
    return digest[:16]


def _prepare_cutoff_mapping(
    tx_cutoff: pd.DataFrame,
    mapping: pd.DataFrame | None,
) -> pd.DataFrame | None:
    """Build a temporally clean mapping from transactions observed <= cutoff.

    Uses genuine seller SKUs where unambiguous in tx_cutoff and falls back
    to the repo's INTERNAL::<product_key> identity convention for historical
    products without a seller SKU (never reading future stock snapshots).
    """
    if tx_cutoff.empty or "product_key" not in tx_cutoff.columns:
        return None
    from sku_forecasting import mapping_template

    hist_map = mapping_template(tx_cutoff)
    if hist_map.empty:
        return None

    # If a caller-supplied mapping has verified SKUs for keys present <= cutoff,
    # prefer those verified SKUs only for keys already observed in tx_cutoff.
    verified_skus: dict[str, str] = {}
    if isinstance(mapping, pd.DataFrame) and not mapping.empty and {"product_key", "SKU"}.issubset(mapping.columns):
        observed_keys = set(hist_map["product_key"].astype(str))
        sub = mapping.loc[mapping["product_key"].astype(str).isin(observed_keys) & mapping["SKU"].notna()]
        for pk, sku in zip(sub["product_key"].astype(str), sub["SKU"].astype(str)):
            s = sku.strip()
            if s and not s.upper().startswith("INTERNAL::"):
                verified_skus[pk] = s

    resolved_skus: list[str] = []
    seen_skus: set[str] = set()
    for pk, raw_sku in zip(
        hist_map["product_key"].astype(str),
        hist_map["SKU"],
    ):
        cand = verified_skus.get(pk) or (str(raw_sku).strip() if pd.notna(raw_sku) and str(raw_sku).strip() else "")
        if cand and cand not in seen_skus:
            seen_skus.add(cand)
            resolved_skus.append(cand)
        else:
            resolved_skus.append(f"INTERNAL::{pk}")

    hist_map["SKU"] = resolved_skus
    in_scope = hist_map["Category"].astype(str).isin(RETROSPECTIVE_CATEGORIES)
    hist_map["active"] = True
    hist_map["category_active"] = in_scope
    hist_map["client_approved"] = False
    hist_map["catalog_active"] = True
    return hist_map


@st.cache_data(show_spinner=False, max_entries=12)
def _run_cached(
    tx_fingerprint: str,
    cutoff: date,
    _transactions: pd.DataFrame,
    _mapping: pd.DataFrame | None = None,
    _config: object | None = None,
) -> dict:
    """Inner cached call; leading underscores skip Streamlit arg hashing."""
    from forecasting_pipeline import run_forecasting_pipeline

    cutoff_ts = pd.Timestamp(cutoff).normalize()
    tx_dates = pd.to_datetime(_transactions["order_date"], errors="coerce").dt.normalize()
    tx_cutoff = _transactions.loc[tx_dates.le(cutoff_ts)].copy()
    if tx_cutoff.empty:
        return {}

    mapping_cutoff = _prepare_cutoff_mapping(tx_cutoff, _mapping)
    results = run_forecasting_pipeline(
        tx_cutoff,
        mapping=mapping_cutoff,
        config=_config,
        coverage_end=cutoff_ts,
        selected_categories_override=RETROSPECTIVE_CATEGORIES,
    )
    if isinstance(results, dict) and mapping_cutoff is not None:
        results["sku_mapping"] = mapping_cutoff
    return results


def run_dynamic_forecast(
    transactions: pd.DataFrame,
    cutoff: date,
    *,
    mapping: pd.DataFrame | None = None,
    config: object | None = None,
) -> dict:
    """Run the approved forecasting pipeline for a historical cutoff.

    Returns the same dict structure as get_forecast_results() so callers
    can reuse existing display helpers unchanged.

    Temporal integrity guarantees
    ──────────────────────────────
    • transactions are pre-filtered to order_date ≤ cutoff before entering
      the pipeline AND inside prepare_sku_history (coverage_end parameter).
    • Mapping is restricted to product_key values observed ≤ cutoff.
    • Fixed retrospective research categories (Kitchenware, Toys,
      Electronics & Accessories) are retained consistently.
    • Model selection, training, and parameter tuning all happen strictly
      before the 7-day forecast horizon (cutoff+1 … cutoff+7).
    • Selling-price estimation uses only completed sales ≤ cutoff
      (enforced inside historical_sku_prices via selection_status).
    • No future data can leak because the cutoff bounds every sub-step.
    """
    if not isinstance(transactions, pd.DataFrame) or transactions.empty:
        return {}
    fingerprint = _tx_fingerprint(transactions)
    return _run_cached(fingerprint, cutoff, transactions, mapping, config)


def dynamic_horizon(cutoff: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Seven-day forecast window that starts the day after the cutoff."""
    start = pd.Timestamp(cutoff) + pd.Timedelta(days=1)
    end   = pd.Timestamp(cutoff) + pd.Timedelta(days=7)
    return start, end


def dynamic_sku_prices(results: dict, transactions: pd.DataFrame, cutoff: date) -> dict[str, float]:
    """Unit prices derived from qualifying sales ≤ cutoff only.

    Delegates to historical_sku_prices which already respects
    selection_status['History Coverage End'] for temporal integrity.
    """
    from utils.forecast_view import historical_sku_prices
    return historical_sku_prices(results, transactions)


def invalidate_dynamic_cache() -> None:
    """Call after a dataset replacement to clear stale cached forecasts."""
    _run_cached.clear()
