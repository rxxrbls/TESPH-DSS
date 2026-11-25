"""Missing refund evidence cannot create a zero rate from metadata alone."""
import pandas as pd
from dataclasses import replace
from three_criterion_mca import RATE, REQUIRED
from test_backend_refinement import covered_inputs
from prescriptive_pipeline import run_prescriptive_pipeline

def test_confirmed_dates_without_snapshot_are_not_zero_evidence():
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    result = run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of='2026-09-28', mca_coverage=coverage)
    assert result['mca_results'].empty
    assert result['mca_audit'][RATE].isna().all()
    assert len(result['risk_results']) == len(result['recommendation_results']) == 2

def test_explicit_confirmed_empty_snapshot_is_distinct_from_missing():
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    result = run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of='2026-09-28', mca_coverage=coverage, mca_return_snapshot=pd.DataFrame(columns=REQUIRED))
    assert result['mca_results'][RATE].eq(0).all()
    assert len(result['mca_results']) == 2


def test_saved_forecast_displays_every_existing_supported_model():
    from sku_forecasting import METHODS
    from utils.forecast_table import sku_forecast_table, forecast_period_units
    frames = [pd.DataFrame({'SKU': str(i), 'Product': 'Test item', 'Category': 'A', 'Method': method,
        'Time': pd.date_range('2026-02-01', periods=7), 'Forecast': [1.0]*7})
        for i, method in enumerate(METHODS)]
    frame = pd.concat(frames, ignore_index=True)
    results = {'forecast_output': frame}
    table = sku_forecast_table(results)
    assert set(table.Method) == set(METHODS)
    assert len(table) == len(METHODS)
    assert forecast_period_units(results, table, '2026-02-02', '2026-02-04').eq(3.0).all()
    assert sku_forecast_table({'forecast_output': frames[0].assign(Method='Unsupported')}).empty


def test_parallel_analytics_caches_do_not_mix_dataset_values():
    from concurrent.futures import ThreadPoolExecutor
    from analytics_calculations import prepare_transactions
    tx, *_ = covered_inputs()
    first = pd.concat([tx]*600, ignore_index=True)
    second = first.copy(deep=True)
    second.loc[0, 'Quantity'] = 17
    expected = [float(first.loc[0, 'Quantity']), 17.0]
    def check(i):
        frame = prepare_transactions((first, second)[i % 2])
        assert frame.loc[0, 'Quantity'] == expected[i % 2]
        frame.loc[0, 'Quantity'] = -1
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(check, range(20)))
    assert prepare_transactions(first).loc[0, 'Quantity'] == expected[0]


def test_restored_bundled_refund_has_exact_original_coverage():
    from mca_refresh import bundled_refund_inputs
    result = bundled_refund_inputs(using_bundled_baseline=True)
    assert len(result['snapshot']) == 3705
    assert result['snapshot']['Return ID'].nunique() == 2839
    assert not result['snapshot'].duplicated(['Return ID', 'product_key']).any()
    assert result['coverage'].established and result['coverage'].order_end == '2026-04-24'
    assert bundled_refund_inputs(using_bundled_baseline=False) == {}


def test_missing_snapshot_cannot_create_zero_rates_through_connected_store(tmp_path):
    import pytest
    from mca_refresh import refresh_connected
    from return_refund_store import refresh_batch, load_evidence
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    db = tmp_path / 'review.db'
    result = refresh_connected(tx, analytics, forecast, stock, coverage=coverage, store_path=db, as_of='2026-09-28')
    assert result['mca_results'].empty and result['mca_audit'][RATE].isna().all()
    assert load_evidence(db) is None
    with pytest.raises(ValueError, match='coverage alone is insufficient'):
        refresh_batch(db, batch_type='return_refund', coverage=coverage, calculate=lambda *_: {})
    assert load_evidence(db) is None


def test_explicit_confirmed_empty_snapshot_persists_and_refreshes(tmp_path):
    from mca_refresh import refresh_connected
    from return_refund_store import load_evidence
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    db = tmp_path / 'review.db'
    result = refresh_connected(tx, analytics, forecast, stock, coverage=coverage,
        snapshot=pd.DataFrame(columns=REQUIRED), store_path=db, as_of='2026-09-28')
    assert result['mca_results'][RATE].eq(0).all() and len(result['mca_results']) == 2
    snapshot, policy = load_evidence(db)
    assert snapshot.empty and list(snapshot.columns) == REQUIRED and policy['established']
    repeat = refresh_connected(tx, analytics, forecast, stock, store_path=db, as_of='2026-09-28')
    pd.testing.assert_frame_equal(result['mca_results'], repeat['mca_results'])


def test_legacy_empty_snapshot_without_schema_is_not_evidence(tmp_path):
    import sqlite3, json
    from dataclasses import asdict
    from return_refund_store import load_evidence, load_persisted_outputs, load_upload_summary
    _, _, _, _, coverage, _ = covered_inputs()
    db = tmp_path / 'legacy.db'
    with sqlite3.connect(db) as conn:
        conn.execute('CREATE TABLE state(name TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        conn.executemany('INSERT INTO state VALUES (?,?)', [('coverage',json.dumps(asdict(coverage))),('snapshot','[]'),('review_state',json.dumps('complete')),('outputs',json.dumps({'mca_results':pd.DataFrame({'SKU':['STALE']}).to_json(orient='table')}))])
    assert load_evidence(db) is None
    assert load_persisted_outputs(db) is None and load_upload_summary(db)['status'] == 'Needs Review'
