"""Phase 2 numerical parity, committed evidence and authority regressions."""
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from methodology_config import ForecastConfig
from sku_forecasting import backtest_sku, sku_metrics, _reference_sku_metrics, _tune_parameter_values, tune_parameters
from runtime_data_store import RuntimeState
from utils import loading_cache, state, recommendation_store as store

@pytest.mark.parametrize('zero_policy', ['denominator_floor', 'return_nan'])
def test_single_pass_metrics_and_nested_selection_exact(zero_policy):
    cfg = ForecastConfig(mape_zero_policy=zero_policy)
    rng = np.random.default_rng(817)
    for values in [np.zeros(100), rng.integers(0,100,150).astype(float), rng.random(120)*100, np.full(90,3.)]:
        data = pd.DataFrame({'Demand':values, 'Time':pd.date_range('2025-01-01',periods=len(values)),
                             'SKU':'0001', 'Product':'P','Category':'C'})
        detail = backtest_sku(data,cfg)
        pd.testing.assert_frame_equal(sku_metrics(detail,cfg),_reference_sku_metrics(detail,cfg),check_exact=True)
        for n in range(cfg.minimum_training_periods,len(data),5):
            assert _tune_parameter_values(values[:n],cfg)==tune_parameters(data.iloc[:n],cfg)[:2]


def test_runtime_cache_session_mutation_isolation():
    rt=RuntimeState(pd.DataFrame({'SKU':['001','002'],'Demand':[1.,2.]}),pd.DataFrame({'id':['a']}),'v1',False)
    for cow in [False,True]:
        with pd.option_context('mode.copy_on_write',cow):
            a=loading_cache._session_runtime_copy(rt); b=loading_cache._session_runtime_copy(rt)
            a.transactions.loc[0,'SKU']='changed'; a.transactions.loc[0,'Demand']=99
            a.batches.loc[0,'id']='changed'
            assert b.transactions.SKU.tolist()==rt.transactions.SKU.tolist()==['001','002']
            assert b.transactions.Demand.tolist()==rt.transactions.Demand.tolist()==[1.,2.]
            assert b.batches.id.tolist()==rt.batches.id.tolist()==['a']


def test_committed_refund_revision_detects_status_quantity_coverage_and_rollback(monkeypatch,tmp_path):
    from test_three_criterion_mca import inputs
    from mca_refresh import save_return_evidence
    from return_refund_store import refresh_batch
    tx, rr, _, cov=inputs(); path=tmp_path/'refund.db'
    monkeypatch.setattr('mca_refresh.review_path',lambda: path)
    def version():return store.dependency_version()
    save_return_evidence(tx,rr,cov,store_path=path); a=version()
    save_return_evidence(tx,rr,cov,store_path=path); assert version()==a
    changed=rr.assign(**{'Return Quantity':3}); save_return_evidence(tx,changed,cov,store_path=path); b=version(); assert b!=a
    changed=changed.assign(**{'Return / Refund Status':'Request Cancelled'}); save_return_evidence(tx,changed,cov,store_path=path); c=version(); assert c!=b
    cov2=replace(cov,export_end='2026-10-17'); save_return_evidence(tx,changed,cov2,store_path=path); d=version(); assert d!=c
    def fail(*_):raise ValueError('injected failure')
    with pytest.raises(ValueError):refresh_batch(path,batch_type='return_refund',snapshot=rr,coverage=cov,calculate=fail)
    assert version()==d


def test_existing_session_refreshes_after_authority_replacement(monkeypatch):
    monkeypatch.delenv('PYTEST_CURRENT_TEST',raising=False)
    old=RuntimeState(pd.DataFrame({'Quantity':[1]}),pd.DataFrame(),'v1',False)
    new=RuntimeState(pd.DataFrame({'Quantity':[2]}),pd.DataFrame(),'v2',False)
    control={'version':('v1',),'runtime':old}
    monkeypatch.setattr(loading_cache,'runtime_source_version',lambda: control['version'])
    monkeypatch.setattr(loading_cache,'load_runtime_for_ui',lambda:control['runtime'])
    monkeypatch.setattr('return_refund_store.load_evidence',lambda _:None)
    monkeypatch.setattr('utils.inventory_store.initialize_bundled_stock',lambda *a,**kw:None)
    monkeypatch.setattr('utils.inventory_store.load_active_inventory_metadata',lambda *a,**kw:None)
    values={'authenticated':True,'authenticated_username':'owner'};monkeypatch.setattr(state.st,'session_state',values)
    state.restore_runtime_authority(); assert values['active_dataset_id']=='v1'
    values.update(analytics_results={'sales_summary':pd.DataFrame({'x':[1]})},forecast_results={'forecast_output':pd.DataFrame({'x':[1]})},mca_results=pd.DataFrame({'x':[1]}),_sf_active_forecast_view=('old',{}))
    assert not state.forecast_authority_changed()
    control.update(version=('v2',),runtime=new); assert state.forecast_authority_changed()
    state.restore_runtime_authority(); assert values['active_dataset_id']=='v2'
    assert values['prepared_transactions'].Quantity.tolist()==[2]
    assert values['forecast_results'] is None and values['analytics_results'] is None and values['mca_results'] is None
    assert '_sf_active_forecast_view' not in values and not state.forecast_authority_changed()


def test_descriptive_column_projection_preserves_cancellation_reasons_and_velocity():
    from test_analytics_calculations import sample_transactions
    from analytics_calculations import calculate_cancellation_indicators
    from analytics_pipeline import run_analytics_pipeline
    tx = sample_transactions()
    extra = tx.iloc[[1]].copy(); extra['Order ID'] = 'O6'
    tx = pd.concat([tx, extra], ignore_index=True)
    tx['Cancel reason'] = ['', 'Buyer cancelled', '', '', '', 'Seller cancelled']
    out = run_analytics_pipeline(tx, coverage_end='2026-02-28')
    pd.testing.assert_frame_equal(out['cancellations'], calculate_cancellation_indicators(tx), check_exact=True)
    assert set(out['cancellations']['Cancel Reason']) == {'Buyer cancelled', 'Seller cancelled'}
    no_movement = run_analytics_pipeline(tx, coverage_end='2026-02-28', include_movement=False)
    pd.testing.assert_frame_equal(out['sales_velocity'], no_movement['sales_velocity'], check_exact=True)
