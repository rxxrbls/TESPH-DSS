"""Backend regression tests for the compact historical forecast cache."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from threading import local
import json
import pandas as pd
import numpy as np
import pytest
from utils import historical_forecast_cache as h
from utils.recommendation_store import _encode_frame, _decode_frame
from utils.forecast_execution import forecast_data_revision
from utils.forecast_table import sku_forecast_table, forecast_period_units
from test_product_history_forecast import transactions


def test_float_serialization_keeps_precision_and_literal_identifiers():
    frame = pd.DataFrame({'SKU': ['0001', '0010', 'A'],
                          'Forecast': [1.2345678901234567, 1e-30, np.nan],
                          'f32': np.array([1.23, 2.3, 1e-20], dtype=np.float32),
                          'Time': pd.date_range('2026-01-01', periods=3)})
    original = frame.copy(deep=True)
    pd.testing.assert_frame_equal(_decode_frame(_encode_frame(frame)), original, check_exact=True)
    pd.testing.assert_frame_equal(frame, original, check_exact=True)
    from base64 import b64encode
    from zlib import compress
    text = frame[['SKU', 'Time']]
    legacy = b64encode(compress(text.to_json(orient='table', date_format='iso').encode())).decode()
    pd.testing.assert_frame_equal(_decode_frame(legacy), text)


@pytest.fixture
def historical(tmp_path, monkeypatch):
    # Actual computation and SQLite persistence, with only the UI session replaced.
    class Sessions:
        def __init__(self): self.local = local()
        def values(self):
            if not hasattr(self.local, 'data'):
                self.local.data = {'authenticated_username': 'owner', 'inventory_snapshot_id': 'stock1'}
            return self.local.data
        def get(self, key, default=None): return self.values().get(key, default)
        def __setitem__(self, key, value): self.values()[key] = value
    sessions = Sessions()
    monkeypatch.setattr(h.st, 'session_state', sessions)
    path = tmp_path / 'historical.db'
    for name in ('_load_db_cached', '_save_db_cached'):
        monkeypatch.setattr(h, name, partial(getattr(h, name), db_path=path))
    calls = []
    original = h._run_fixed_scope_historical_forecast
    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(h, '_run_fixed_scope_historical_forecast', counted)
    tx = transactions()
    cut = tx.order_date.iloc[85].date()
    def fetch(cutoff=cut, cats=frozenset({'Kitchenware'}), display=True, frame=tx):
        return h.get_historical_cutoff_forecast(frame, cutoff, dataset_id='sales1',
            official_categories=cats, display_only=display, dataset_revision=forecast_data_revision(frame))
    return sessions, calls, fetch, tx, cut


def test_history_cache_scope_concurrency_and_display_projection(historical):
    sessions, calls, fetch, tx, cut = historical
    # Different thread-local sessions request the same owner/cutoff simultaneously.
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: fetch(), range(2)))
    assert a['status'] == b['status'] == 'ready'
    assert len(calls) == 1
    assert 'validation_detail' not in a['results']
    assert 'validation_positive_pairs' in a['results']
    pd.testing.assert_frame_equal(a['results']['forecast_output'], b['results']['forecast_output'], check_dtype=False, check_exact=True)
    active = fetch(); assert fetch() is active
    full = fetch(display=False)
    assert not full['results']['validation_detail'].empty
    assert len(calls) == 1
    assert 'forecast_results' not in sessions.values()
    table = sku_forecast_table(active['results'])
    assert not table.empty
    for _ in range(20):
        totals = forecast_period_units(active['results'], table, pd.Timestamp(cut)+pd.Timedelta(days=1), pd.Timestamp(cut)+pd.Timedelta(days=3))
        assert totals.sum() == 6
    assert len(calls) == 1
    other_cut = tx.order_date.iloc[86].date()
    assert fetch(other_cut)['status'] == 'ready'
    assert fetch()['status'] == 'ready' and len(calls) == 2
    sessions['authenticated_username'] = 'other'
    assert fetch()['status'] == 'ready' and len(calls) == 3
    sessions['inventory_snapshot_id'] = 'stock2'
    assert fetch()['status'] == 'ready' and len(calls) == 4
    changed = tx.copy(); changed.loc[0, 'Quantity'] = 3
    assert fetch(frame=changed)['status'] == 'ready' and len(calls) == 5


def test_history_future_sales_do_not_leak(historical):
    sessions, calls, fetch, tx, cut = historical
    a = fetch(display=False)
    changed = tx.copy()
    changed.loc[changed.order_date.gt(pd.Timestamp(cut)), ['Quantity', 'Total Buyer Payment']] = [9999, 99999]
    b = fetch(frame=changed, display=False)
    assert len(calls) == 2
    for key in ('forecast_output', 'validation_metrics', 'best_methods', 'validation_detail'):
        pd.testing.assert_frame_equal(a['results'][key], b['results'][key], check_exact=True)
