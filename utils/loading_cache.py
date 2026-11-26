"""Bounded, copy-on-read caches for authenticated dashboard loading."""
from hashlib import sha256
from pathlib import Path

import pandas as pd
import streamlit as st


def _file_version(path):
    path = Path(path).resolve()
    try:
        stat = path.stat()
        return str(path), stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except FileNotFoundError:
        return str(path), None


@st.cache_data(max_entries=1, show_spinner=False)
def _runtime(version):
    from runtime_data_store import load_active_state
    return load_active_state()


def load_runtime_for_ui():
    from etl_config import RUNTIME_DB_PATH
    from runtime_data_store import BASELINE_PATH
    # Runtime publication replaces the database atomically. Include WAL changes
    # and baseline changes too; never key mutable source data by row count alone.
    version = tuple(_file_version(p) for p in
                    (RUNTIME_DB_PATH, str(RUNTIME_DB_PATH) + "-wal", BASELINE_PATH))
    return _runtime(version)


@st.cache_data(max_entries=2, show_spinner=False)
def _analytics(fingerprint, implementation, _transactions):
    from analytics_pipeline import run_analytics_pipeline
    return run_analytics_pipeline(_transactions)


def load_analytics_for_ui(transactions):
    # Streamlit samples large DataFrames by default. Explicitly fingerprint ALL
    # rows so corrections anywhere in the dataset invalidate this cache.
    digest = sha256(pd.util.hash_pandas_object(transactions, index=True).values.tobytes()).hexdigest()
    fingerprint = (tuple(transactions.columns), tuple(map(str, transactions.dtypes)), digest)
    root = Path(__file__).resolve().parents[1]
    implementation = tuple(sha256((root / name).read_bytes()).hexdigest() for name in
                           ("sales_processing.py", "analytics_pipeline.py", "analytics_calculations.py", "methodology_config.py"))
    return _analytics(fingerprint, implementation, transactions)


@st.cache_data(max_entries=2, show_spinner=False)
def _stock_forecast(
    txns_fingerprint,
    crosswalk_fingerprint,
    snapshot_id,
    stock_as_of_iso,
    max_stock_age_days,
    implementation,
    _transactions,
    _crosswalk,
):
    from forecasting_pipeline import run_forecasting_pipeline
    from prescriptive_pipeline import build_sku_mapping_from_stock_upload

    as_of_ts = pd.Timestamp(stock_as_of_iso)
    mapping, inventory_review = build_sku_mapping_from_stock_upload(
        _transactions,
        _crosswalk,
        stock_as_of=as_of_ts,
        as_of=as_of_ts,
        max_stock_age_days=int(max_stock_age_days),
    )
    forecasts = run_forecasting_pipeline(_transactions, mapping=mapping)
    forecasts["inventory_review"] = inventory_review
    forecasts["sku_mapping"] = mapping
    return forecasts


def load_stock_forecast_for_ui(
    transactions: pd.DataFrame,
    crosswalk: pd.DataFrame,
    *,
    snapshot_id: str,
    stock_as_of,
    max_stock_age_days: int,
):
    """Cache stock-linked SKU mapping and forecasting across sessions/reruns."""
    from utils.recommendation_store import forecast_version

    txns_digest = sha256(pd.util.hash_pandas_object(transactions, index=True).values.tobytes()).hexdigest()
    txns_fp = (tuple(transactions.columns), tuple(map(str, transactions.dtypes)), txns_digest)
    cw_digest = sha256(pd.util.hash_pandas_object(crosswalk, index=True).values.tobytes()).hexdigest()
    cw_fp = (tuple(crosswalk.columns), tuple(map(str, crosswalk.dtypes)), cw_digest)
    return _stock_forecast(
        txns_fp,
        cw_fp,
        str(snapshot_id),
        pd.Timestamp(stock_as_of).normalize().isoformat(),
        int(max_stock_age_days),
        forecast_version(),
        transactions,
        crosswalk,
    )
