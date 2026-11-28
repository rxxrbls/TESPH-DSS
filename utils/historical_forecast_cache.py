"""Isolated, dataset- and cutoff-scoped cache for historical Sales Forecast exploration.

Never writes to official stock-linked recommendation bundles or session forecast_results.
Prevents future transaction, price, and stock-snapshot leakage when computing earlier cutoffs.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
import json
import logging
from hashlib import sha256
from time import perf_counter
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from analytics_calculations import _clean_text
from methodology_config import ForecastConfig
from forecasting_calculations import select_best_forecast_method
from sku_forecasting import (
    CATEGORY_VALIDATION_COLUMNS,
    DETAIL_COLUMNS,
    FORECAST_COLUMNS,
    HISTORY_COLUMNS,
    METRIC_COLUMNS,
    _predict,
    backtest_sku,
    mapping_template,
    prepare_sku_history,
    sku_metrics,
    tune_parameters,
    validate_mapping,
)
from utils.forecast_execution import FORECAST_EXECUTION_LOCK, forecast_data_revision
from utils.runtime_paths import OPERATIONAL_DB_PATH
from utils.inventory_store import _connect
from utils.recommendation_store import _decode_frame, _encode_frame, forecast_version

_LOG = logging.getLogger(__name__)
_HISTORICAL_IMPLEMENTATION = sha256(Path(__file__).read_bytes()).hexdigest()
# One expensive historical computation at a time per server process; a second
# request rechecks persistent storage after acquiring the lock. No per-key lock leak.
_FORECAST_LOCK = FORECAST_EXECUTION_LOCK
_DISPLAY_KEYS = frozenset({"forecast_output", "product_forecast", "category_forecast",
    "validation_metrics", "best_methods", "category_eligibility", "selection_status",
    "sku_mapping", "_historical_exploration", "_historical_cutoff",
    "_retrospective_categories", "validation_positive_pairs"})


def _display_results(results: dict) -> dict:
    view = {k: v for k, v in results.items() if k in _DISPLAY_KEYS}
    detail = results.get("validation_detail")
    if "validation_positive_pairs" not in view and isinstance(detail, pd.DataFrame):
        view["validation_positive_pairs"] = detail.loc[
            pd.to_numeric(detail["Actual"], errors="coerce").gt(0), ["SKU", "Method"]
        ].drop_duplicates().reset_index(drop=True)
    return view


_EXCLUDED_FORECAST_KEYS = frozenset({"forecasting_dataset", "sku_dataset"})


def _ensure_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS historical_forecast_cache (
            dataset_id TEXT NOT NULL,
            cutoff_date TEXT NOT NULL,
            forecast_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            reason TEXT NOT NULL,
            payload TEXT NOT NULL,
            display_payload TEXT,
            PRIMARY KEY(dataset_id, cutoff_date, forecast_version)
        )
        """
    )
    if "display_payload" not in {row[1] for row in conn.execute("PRAGMA table_info(historical_forecast_cache)")}:
        # Older installations have only the complete audit payload. Add a
        # display projection without changing any previously saved evidence.
        conn.execute("ALTER TABLE historical_forecast_cache ADD COLUMN display_payload TEXT")


def _encode_results(results: dict) -> str:
    def encode(value):
        if isinstance(value, pd.DataFrame):
            if len(value) > 50_000:
                return {
                    "frame_chunks": [
                        _encode_frame(value.iloc[start : start + 50_000])
                        for start in range(0, len(value), 50_000)
                    ]
                }
            return {"compressed_frame": _encode_frame(value)}
        if isinstance(value, dict):
            return {"mapping": {k: encode(v) for k, v in value.items() if k not in _EXCLUDED_FORECAST_KEYS}}
        if isinstance(value, (list, tuple)):
            return {"list": [encode(v) for v in value]}
        return {"value": value}

    return json.dumps(encode(results), separators=(",", ":"))


def _decode_results(payload_str: str, *, display_only=False) -> dict:
    data = json.loads(payload_str)

    def decode(value):
        if isinstance(value, dict):
            if "frame_chunks" in value:
                return pd.concat([_decode_frame(c) for c in value["frame_chunks"]])
            if "compressed_frame" in value:
                return _decode_frame(value["compressed_frame"])
            if "mapping" in value:
                return {k: decode(v) for k, v in value["mapping"].items()}
            if "list" in value:
                return [decode(v) for v in value["list"]]
            if "value" in value:
                return value["value"]
        return value

    if display_only and "mapping" in data:
        data = {"mapping": {k: v for k, v in data["mapping"].items() if k in _DISPLAY_KEYS}}
    return decode(data)


def _load_db_cached(dataset_id: str, cutoff_iso: str, f_ver: str, *, db_path=OPERATIONAL_DB_PATH, display_only=False) -> dict | None:
    path = Path(db_path)
    if not dataset_id or not cutoff_iso or not f_ver or not path.is_file():
        return None
    with closing(_connect(path)) as conn:
        _ensure_table(conn)
        projection = "COALESCE(display_payload, payload)" if display_only else "payload"
        row = conn.execute(
            f"SELECT status, reason, {projection} AS payload FROM historical_forecast_cache "
            "WHERE dataset_id=? AND cutoff_date=? AND forecast_version=?",
            (str(dataset_id), str(cutoff_iso), str(f_ver)),
        ).fetchone()
    if row is None:
        return None
    decoded = _decode_results(row["payload"], display_only=display_only) if row["payload"] else {}
    return {"status": row["status"], "reason": row["reason"], "results": decoded}


def _save_db_cached(
    dataset_id: str,
    cutoff_iso: str,
    f_ver: str,
    status: str,
    reason: str,
    results: dict,
    *,
    db_path=OPERATIONAL_DB_PATH,
) -> None:
    if not dataset_id or not cutoff_iso or not f_ver:
        return
    payload = _encode_results(results) if results else ""
    display_payload = _encode_results(_display_results(results)) if results else ""
    with closing(_connect(db_path)) as conn, conn:
        _ensure_table(conn)
        conn.execute(
            "INSERT OR REPLACE INTO historical_forecast_cache "
            "(dataset_id, cutoff_date, forecast_version, created_at, status, reason, payload, display_payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(dataset_id),
                str(cutoff_iso),
                str(f_ver),
                datetime.now(timezone.utc).isoformat(),
                str(status),
                str(reason),
                payload,
                display_payload,
            ),
        )
        # Keep only the most recent six historical results per dataset and 24 overall.
        conn.execute("DELETE FROM historical_forecast_cache WHERE dataset_id=? AND rowid NOT IN (SELECT rowid FROM historical_forecast_cache WHERE dataset_id=? ORDER BY created_at DESC, rowid DESC LIMIT 6)", (str(dataset_id), str(dataset_id)))
        conn.execute("DELETE FROM historical_forecast_cache WHERE rowid NOT IN (SELECT rowid FROM historical_forecast_cache ORDER BY created_at DESC, rowid DESC LIMIT 24)")


def build_historical_mapping(past_tx: pd.DataFrame, selected_cats: set[str]) -> pd.DataFrame:
    """Build point-in-time historical SKU mapping from past transactions only.

    Never reads future transactions or a later stock snapshot.
    Unique source SKU Reference No. values are kept as literal text SKUs;
    missing or ambiguous/shared seller codes keep an internal per-product key
    so distinct products are never merged or silently dropped.
    """
    if past_tx.empty or not selected_cats:
        return pd.DataFrame(
            columns=[
                "product_key", "SKU", "Product", "Category",
                "active", "category_active", "client_approved", "catalog_active",
                "Seller SKU", "match_status", "mapping_review_required", "Eligibility Basis",
            ]
        )

    cols = ["product_key", "final_base_product_name", "final_category"]
    if "SKU Reference No." in past_tx:
        cols.append("SKU Reference No.")
    in_cat = past_tx.loc[past_tx["final_category"].astype(str).isin(selected_cats), cols]
    if in_cat.empty:
        return pd.DataFrame(
            columns=[
                "product_key", "SKU", "Product", "Category",
                "active", "category_active", "client_approved", "catalog_active",
                "Seller SKU", "match_status", "mapping_review_required", "Eligibility Basis",
            ]
        )

    pairs = (
        in_cat[["product_key", "final_base_product_name", "final_category"]]
        .drop_duplicates(subset=["product_key"])
        .rename(columns={"final_base_product_name": "Product", "final_category": "Category"})
        .copy()
    )

    if "SKU Reference No." in in_cat.columns:
        refs = (
            in_cat.assign(_sku=_clean_text(in_cat["SKU Reference No."]))[["product_key", "_sku"]]
            .dropna(subset=["_sku"])
            .drop_duplicates()
        )
        key_counts = refs["product_key"].value_counts()
        sku_counts = refs["_sku"].value_counts()
        unique_pairs = refs.loc[
            refs["product_key"].map(key_counts).eq(1) & refs["_sku"].map(sku_counts).eq(1)
        ]
        unique_map = unique_pairs.set_index("product_key")["_sku"].to_dict()
        single_key_map = refs.loc[refs["product_key"].map(key_counts).eq(1)].set_index("product_key")["_sku"].to_dict()
    else:
        unique_map = {}
        single_key_map = {}

    skus = []
    seller_skus = []
    review_flags = []
    match_statuses = []
    for key in pairs["product_key"]:
        if key in unique_map:
            code = str(unique_map[key])
            skus.append(code)
            seller_skus.append(code)
            review_flags.append(False)
            match_statuses.append("candidate")
        elif key in single_key_map:
            skus.append(f"INTERNAL::{key}")
            seller_skus.append(str(single_key_map[key]))
            review_flags.append(True)
            match_statuses.append("conflict")
        else:
            skus.append(f"INTERNAL::{key}")
            seller_skus.append(pd.NA)
            review_flags.append(False)
            match_statuses.append("candidate")

    pairs["SKU"] = skus
    pairs["Seller SKU"] = seller_skus
    pairs["mapping_review_required"] = review_flags
    pairs["match_status"] = match_statuses
    pairs["active"] = True
    pairs["category_active"] = True
    pairs["client_approved"] = True
    pairs["catalog_active"] = False
    pairs["Eligibility Basis"] = "Historical sales activity on or before cutoff (no later stock snapshot)"
    return pairs.reset_index(drop=True)


def supported_historical_cutoff_bounds(
    transactions: pd.DataFrame | None,
    official_categories: frozenset[str] | set[str],
    max_cutoff: date | None = None,
) -> tuple[date | None, date | None]:
    """Return inclusive (min_cutoff, max_cutoff) supported by SKU training history."""
    if transactions is None or not isinstance(transactions, pd.DataFrame) or transactions.empty:
        return None, None
    if "order_date" not in transactions.columns or "final_category" not in transactions.columns:
        return None, None
    cats = {str(c) for c in official_categories if str(c).strip()}
    if not cats:
        return None, None
    dates = pd.to_datetime(transactions["order_date"], errors="coerce").dt.normalize()
    in_scope = dates.loc[dates.notna() & transactions["final_category"].astype(str).isin(cats)]
    if in_scope.empty:
        return None, None
    cfg = ForecastConfig()
    # A product needs minimum_training_periods + horizon calendar days from its first sale.
    min_required_days = int(cfg.minimum_training_periods) + int(cfg.horizon)
    earliest_supported = in_scope.min().date() + timedelta(days=min_required_days - 1)
    all_valid = dates.dropna()
    latest_tx = all_valid.max().date() if not all_valid.empty else earliest_supported
    latest_supported = min(latest_tx, max_cutoff) if max_cutoff is not None else latest_tx
    if earliest_supported > latest_supported:
        return None, None
    return earliest_supported, latest_supported


def _run_fixed_scope_historical_forecast(
    past_tx: pd.DataFrame,
    mapping: pd.DataFrame,
    config: ForecastConfig,
    cutoff_ts: pd.Timestamp,
    official_cats: set[str],
) -> dict:
    """Run SKU forecasting anchored to ``official_cats`` using only ``past_tx``.

    Unlike ``run_sku_forecasting()``, this preserves the fixed retrospective Top 3
    category scope instead of re-applying the 24-month category-selection window,
    while still enforcing the exact individual SKU training-history requirement
    (``minimum_training_periods + horizon``) using data on or before ``cutoff_ts``.
    """
    config.validate()
    selected_category_ids = set(official_cats)
    approved = validate_mapping(mapping)
    candidates = approved.loc[
        approved["active"]
        & approved["category_active"]
        & (approved["client_approved"] | approved["catalog_active"])
        & approved["Category"].astype("string").isin(selected_category_ids),
        "product_key",
    ]
    history_source = past_tx.loc[past_tx["product_key"].astype("string").isin(candidates)]
    history = prepare_sku_history(history_source, config, coverage_end=cutoff_ts)

    results = {
        "validation_detail": pd.DataFrame(columns=DETAIL_COLUMNS),
        "category_validation_detail": pd.DataFrame(columns=CATEGORY_VALIDATION_COLUMNS),
        "validation_metrics": pd.DataFrame(columns=METRIC_COLUMNS),
        "best_methods": pd.DataFrame(columns=METRIC_COLUMNS),
        "forecast_output": pd.DataFrame(columns=FORECAST_COLUMNS),
        "product_forecast": pd.DataFrame(columns=["Product", "Category", "Time", "Forecast"]),
        "category_forecast": pd.DataFrame(columns=["Category", "Time", "Forecast"]),
        "category_eligibility": pd.DataFrame(
            [{"Category": c, "Selected": False} for c in sorted(selected_category_ids)]
        ),
        "parameter_search": pd.DataFrame(columns=["SKU", "Method", "MA Window", "ES Alpha", "RMSE", "MAE"]),
        "methodology": pd.DataFrame([{"Parameter": k, "Value": str(v)} for k, v in asdict(config).items()]),
        "inventory_review": pd.DataFrame(),
    }

    keys = mapping_template(past_tx).rename(columns={"product_key": "Product Key"})[
        ["Product Key", "SKU", "Product", "Category"]
    ]
    eligibility = keys.rename(columns={"SKU": "Source SKU"})
    eligibility = eligibility.merge(
        approved.rename(columns={"product_key": "Product Key", "Product": "Mapped Product", "Category": "Mapped Category"}),
        on="Product Key", how="left", validate="one_to_one",
    )
    eligibility["Reason"] = np.select(
        [
            eligibility["SKU"].isna(),
            ~(eligibility["client_approved"].eq(True) | eligibility["catalog_active"].eq(True)),
            ~eligibility["category_active"].eq(True),
            ~eligibility["active"].eq(True),
            ~eligibility["Mapped Category"].astype("string").isin(selected_category_ids),
            ~eligibility["Product Key"].isin(history["Product Key"]),
        ],
        [
            "Missing SKU mapping", "Not client-approved", "Inactive category", "Inactive SKU",
            "Outside retrospective Top 3 category scope", "No complete history",
        ],
        default="Eligible",
    )
    eligibility["Eligible"] = eligibility["Reason"].eq("Eligible")
    eligible_map = eligibility.loc[eligibility["Eligible"], ["Product Key", "SKU", "Mapped Product", "Mapped Category"]]
    mapped = history.drop(columns=["SKU", "Product", "Category"]).merge(eligible_map, on="Product Key", validate="many_to_one")
    mapped = mapped.rename(columns={"Mapped Product": "Product", "Mapped Category": "Category"})
    sku_data = mapped.groupby(["SKU", "Product", "Category", "Time"], sort=True).agg(
        Demand=("Demand", "sum"), Revenue=("Revenue", "sum"), Observed=("Observed", "any")
    ).reset_index()
    del mapped, history

    details, forecasts, winners, searches, metric_parts = [], [], [], [], []
    for sku, data in sku_data.groupby("SKU", sort=True):
        data = data.sort_values("Time").reset_index(drop=True)
        detail = backtest_sku(data, config)
        if detail.empty:
            selected = eligibility["SKU"].eq(sku)
            eligibility.loc[selected, "Eligible"] = False
            eligibility.loc[selected, "Reason"] = "Insufficient history for training and holdout horizon"
            continue
        details.append(detail)
        metrics = sku_metrics(detail, config)
        metric_parts.append(metrics)
        winner = select_best_forecast_method(metrics, primary_metric=config.primary_metric, secondary_metric=config.secondary_metric)
        if config.mape_zero_policy == "denominator_floor":
            winner["Selection Basis"] = "Adjusted MAPE, RMSE"
        winners.append(winner)
        window, alpha, search = tune_parameters(data, config)
        searches.append(search.assign(SKU=sku))
        method = winner["Method"].iloc[0]
        forecast = _predict(data, method, config, window, alpha, config.horizon)
        forecast["SKU"] = sku
        forecast["Product"] = data["Product"].iloc[0]
        forecast["MA Window"] = window if method == "Moving Average" else np.nan
        forecast["ES Alpha"] = alpha if method == "Exponential Smoothing" else np.nan
        for metric in ("MAE", "RMSE", "MAPE", "Raw MAPE", "MAPE Status", "Selection Basis", "R2"):
            forecast[metric] = winner[metric].iloc[0]
        forecasts.append(forecast)

    results["eligibility"] = eligibility
    forecasted_cats: set[str] = set()
    if details:
        results["validation_detail"] = pd.concat(details, ignore_index=True)
        results["category_validation_detail"] = (
            results["validation_detail"]
            .groupby(["Category", "Time", "Method"], as_index=False)[["Actual", "Forecast"]]
            .sum()
        )[CATEGORY_VALIDATION_COLUMNS]
        results["validation_metrics"] = pd.concat(metric_parts, ignore_index=True)[METRIC_COLUMNS]
        results["best_methods"] = pd.concat(winners, ignore_index=True)[METRIC_COLUMNS + ["Selection Basis"]]
        results["parameter_search"] = pd.concat(searches, ignore_index=True)
        output = pd.concat(forecasts, ignore_index=True)[FORECAST_COLUMNS]
        output["Forecast"] = output["Forecast"].apply(lambda v: 0.0 if abs(float(v)) < 1e-6 else float(v))
        results["forecast_output"] = output
        results["product_forecast"] = output.groupby(["Product", "Category", "Time"], as_index=False)["Forecast"].sum()
        results["category_forecast"] = output.groupby(["Category", "Time"], as_index=False)["Forecast"].sum()
        forecasted_cats = set(output["Category"].dropna().astype(str).unique())

    results["category_eligibility"] = pd.DataFrame(
        [{"Category": c, "Selected": c in forecasted_cats} for c in sorted(selected_category_ids)]
    )
    output = results["forecast_output"]
    results["selection_status"] = pd.DataFrame([{
        "Status": "Ready" if not output.empty else "No eligible SKU forecasts",
        "Forecast SKU Count": output["SKU"].nunique(),
        "Selected Category Count": len(forecasted_cats),
        "Selected Categories": ", ".join(sorted(forecasted_cats)),
        "Methodology Status": "Retrospective fixed Top 3 exploration; SKU eligibility from cutoff sales only",
        "Approval Reference": config.approval_reference,
        "History Coverage End": cutoff_ts,
        "Training Calendar Coverage": "Assumed continuity; not independently confirmed",
        "Forecast End": output["Time"].max() if not output.empty else pd.NaT,
        "Historical Only": bool(not output.empty and output["Time"].max().normalize() < pd.Timestamp.today().normalize()),
    }])
    return results


def _compute_cached_historical(
    dataset_id: str,
    cutoff_iso: str,
    f_ver: str,
    official_cats_key: str,
    _transactions: pd.DataFrame,
    *, display_only=False,
) -> dict:
    combined_ver = f"{f_ver}|fixed_top3_v4={official_cats_key}"
    db_hit = _load_db_cached(dataset_id, cutoff_iso, combined_ver, display_only=display_only)
    if db_hit is not None:
        _LOG.warning("Historical forecast cache hit: persistent")
        return db_hit
    _LOG.warning("Historical forecast cache miss: computing")

    cutoff_ts = pd.Timestamp(cutoff_iso).normalize()
    dates = pd.to_datetime(_transactions["order_date"], errors="coerce").dt.normalize()
    from analytics_calculations import REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN
    cols = [*REQUIRED_SOURCE_COLUMNS]
    if SERVICE_FEE_SOURCE_COLUMN in _transactions:
        cols.append(SERVICE_FEE_SOURCE_COLUMN)
    past_tx = _transactions.loc[dates.le(cutoff_ts), cols]

    if past_tx.empty:
        out = {
            "status": "unsupported",
            "reason": f"No historical sales records exist on or before {cutoff_ts:%B %d, %Y}.",
            "results": {},
        }
        _save_db_cached(dataset_id, cutoff_iso, combined_ver, out["status"], out["reason"], {})
        return out

    official_cats = set(json.loads(official_cats_key)) if official_cats_key else set()
    if not official_cats:
        out = {
            "status": "unsupported",
            "reason": "Official forecast categories are unavailable to anchor historical exploration.",
            "results": {},
        }
        _save_db_cached(dataset_id, cutoff_iso, combined_ver, out["status"], out["reason"], {})
        return out

    cfg = ForecastConfig()
    hist_mapping = build_historical_mapping(past_tx, official_cats)
    if hist_mapping.empty:
        out = {
            "status": "unsupported",
            "reason": (
                f"No products in the selected forecast categories "
                f"({', '.join(sorted(official_cats))}) have sales records "
                f"on or before {cutoff_ts:%B %d, %Y}."
            ),
            "results": {},
        }
        _save_db_cached(dataset_id, cutoff_iso, combined_ver, out["status"], out["reason"], {})
        return out

    results = _run_fixed_scope_historical_forecast(
        past_tx, hist_mapping, cfg, cutoff_ts, official_cats
    )
    results["sku_mapping"] = hist_mapping
    results["_historical_exploration"] = True
    results["_historical_cutoff"] = cutoff_iso
    results["_retrospective_categories"] = sorted(
        set(results["forecast_output"]["Category"].dropna().astype(str))
        if not results["forecast_output"].empty else set()
    )

    trimmed = {k: v for k, v in results.items() if k not in _EXCLUDED_FORECAST_KEYS}
    trimmed.update({"validation_positive_pairs": _display_results(trimmed)["validation_positive_pairs"]})
    del results, past_tx
    forecast_out = trimmed.get("forecast_output")
    min_days = int(cfg.minimum_training_periods) + int(cfg.horizon)
    if forecast_out is None or getattr(forecast_out, "empty", True):
        out = {
            "status": "unsupported",
            "reason": (
                f"Historical forecasts require at least {min_days} days of prior sales history "
                f"for a product in the selected categories ({', '.join(sorted(official_cats))}). "
                f"Not enough daily sales history is recorded through {cutoff_ts:%B %d, %Y} to produce a forecast."
            ),
            "results": trimmed,
        }
    else:
        out = {"status": "ready", "reason": "", "results": trimmed}

    _save_db_cached(dataset_id, cutoff_iso, combined_ver, out["status"], out["reason"], trimmed)
    if display_only:
        out["results"] = _display_results(trimmed)
    return out


def get_historical_cutoff_forecast(
    transactions: pd.DataFrame,
    cutoff: date,
    *,
    dataset_id: str | None,
    official_categories: frozenset[str] | None = None,
    display_only: bool = False,
    dataset_revision: str | None = None,
) -> dict:
    """Return a cached or newly computed historical 7-day forecast for `cutoff`.

    Uses the official Top 3 category scope (``official_categories``) so that
    historical exploration always targets the same categories as the current
    forecast.  Individual product forecasts are still determined only from
    transactions on or before the cutoff; products without sufficient training
    history simply produce no forecast for that date.
    """
    if transactions is None or transactions.empty or "order_date" not in transactions.columns:
        return {"status": "unsupported", "reason": "Historical transaction data is unavailable.", "results": {}}
    official_cats_key = json.dumps(sorted(official_categories or ()), separators=(",", ":"))
    if not dataset_id:
        # Never share a generic cache key across unrelated transaction snapshots.
        digest = sha256(pd.util.hash_pandas_object(transactions, index=True).values.tobytes())
        digest.update(repr((tuple(transactions.columns), tuple(map(str, transactions.dtypes)))).encode())
        dataset_id = "content-" + digest.hexdigest()
    # A data revision is represented by the governed dataset_id. Bind the saved
    # result to the authenticated owner, stock snapshot, category scope and code version.
    owner = str(st.session_state.get("authenticated_username") or "offline")
    snapshot = str(st.session_state.get("inventory_snapshot_id") or "")
    revision = dataset_revision or forecast_data_revision(transactions)
    scoped_dataset = sha256(json.dumps([owner, str(dataset_id), revision, snapshot]).encode()).hexdigest()
    version = forecast_version() + ":" + _HISTORICAL_IMPLEMENTATION
    key = (scoped_dataset, cutoff.isoformat(), version, official_cats_key)
    if display_only:
        active = st.session_state.get("_sf_active_forecast_view")
        if active is not None and active[0] == key:
            _LOG.debug("Historical forecast cache hit: active view")
            return active[1]
    combined_ver = f"{version}|fixed_top3_v4={official_cats_key}"
    with _FORECAST_LOCK:
        cached = _load_db_cached(scoped_dataset, cutoff.isoformat(), combined_ver, display_only=display_only)
        if cached is not None:
            _LOG.warning("Historical forecast cache hit: persistent")
            entry = cached
        else:
            dates = pd.to_datetime(transactions["order_date"], errors="coerce").dropna().dt.normalize()
            if dates.empty:
                return {"status": "unsupported", "reason": "Historical transaction dates are unavailable.", "results": {}}
            min_date = dates.min().date()
            max_date = dates.max().date()
            if cutoff < min_date or cutoff > max_date:
                return {
                    "status": "unsupported",
                    "reason": (
                        f"Historical cutoff {cutoff:%B %d, %Y} is outside the recorded sales coverage "
                        f"({min_date:%B %d, %Y} – {max_date:%B %d, %Y})."
                    ),
                    "results": {},
                }
            if official_categories:
                min_supported, max_supported = supported_historical_cutoff_bounds(
                    transactions, official_categories, max_cutoff=max_date
                )
                if min_supported is not None and cutoff < min_supported:
                    return {
                        "status": "unsupported",
                        "reason": (
                            f"Historical forecasts require at least 44 days of prior sales history "
                            f"for at least one product in the selected categories. "
                            f"The earliest supported cutoff date is {min_supported:%B %d, %Y}."
                        ),
                        "results": {},
                    }
            t = perf_counter()
            entry = _compute_cached_historical(scoped_dataset, cutoff.isoformat(), version,
                official_cats_key, transactions, display_only=display_only)
            _LOG.warning("Historical forecast request completed: %.3fs; status=%s", perf_counter()-t, entry["status"])
    if display_only and entry["status"] == "ready":
        st.session_state["_sf_active_forecast_view"] = (key, entry)
    return entry
