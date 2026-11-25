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
