"""Regression tests for the November archive audit (no production test data)."""
import pandas as pd
import numpy as np
import pytest
from utils.filter_identity import product_choices, exact_product_rows
from utils.forecast_table import sku_forecast_table, sku_forecast_horizon
from utils.forecast_view import historical_sku_prices
from prescriptive_pipeline import _safe_inventory
from final_etl_handoff import product_dimension_from_prepared


def forecasts():
    return pd.DataFrame({'SKU': '001', 'Product': 'Example', 'Category': 'A',
                         'Method': 'Moving Average', 'Time': pd.date_range('2026-02-01', periods=7), 'Forecast': [0.,1.,2.,3.,4.,5.,6.]})


def test_valid_forecast_keeps_zero_and_real_period():
    frame = forecasts()
    result = {'forecast_output': frame}
    summary = sku_forecast_table(result)
    assert summary.iloc[0]['7-Day Projected Units'] == 21
    assert summary.iloc[0]['Category'] == 'A'
    assert sku_forecast_horizon(result, summary) == (pd.Timestamp('2026-02-01'), pd.Timestamp('2026-02-07'))
    pd.testing.assert_frame_equal(frame, forecasts())


@pytest.mark.parametrize('corruption', ['duplicate','gap','nan','inf','negative','method','category','missing_date'])
def test_invalid_saved_series_are_not_reported_as_valid_forecasts(corruption):
    frame = forecasts()
    if corruption == 'duplicate': frame = pd.concat([frame, frame.iloc[:1]])
    elif corruption == 'gap': frame.loc[6,'Time'] = pd.Timestamp('2026-02-09')
    elif corruption == 'nan': frame.loc[0,'Forecast'] = np.nan
    elif corruption == 'inf': frame.loc[0,'Forecast'] = np.inf
    elif corruption == 'negative': frame.loc[0,'Forecast'] = -1
    elif corruption == 'method': frame.loc[0,'Method'] = 'Exponential Smoothing'
    elif corruption == 'category': frame.loc[0,'Category'] = 'B'
    elif corruption == 'missing_date': frame.loc[0,'Time'] = pd.NaT
    assert sku_forecast_table({'forecast_output':frame}).empty


def test_scope_does_not_allow_injected_category_and_ambiguous_period():
    frame=forecasts()
    outside=frame.assign(SKU='002',Category='B',Time=frame.Time+pd.Timedelta(days=7))
    merged=pd.concat([frame,outside])
    assert sku_forecast_table({'forecast_output':merged}).empty
    scoped=sku_forecast_table({'forecast_output':merged,'category_eligibility':pd.DataFrame({'Category':['A','B'],'Selected':[True,False]})})
    assert scoped.SKU.tolist()==['001']


def test_exact_identity_is_not_substring_and_keeps_original_rank():
    frame=pd.DataFrame({'SKU':['001','0010','NA'], 'Product':['Same','Same','Same'],'Priority Rank':[2,4,7]})
    assert set(product_choices(frame,'SKU','Product','SKU'))=={'001','0010','NA'}
    selected=exact_product_rows(frame,'SKU','001')
    assert selected['Priority Rank'].tolist()==[2]
    assert exact_product_rows(frame,'SKU','1').empty
    assert len(exact_product_rows(frame,'SKU',None))==3


def test_historical_price_uses_saved_cutoff():
    tx=pd.DataFrame({'product_key':['p','p'],'Quantity':[2,2],'Total Buyer Payment':[20,200], 'Order Status':['Completed','Completed'],'order_date':['2026-01-01','2026-02-01']})
    result={'sku_mapping':pd.DataFrame({'SKU':['001'],'product_key':['p']}),'selection_status':pd.DataFrame({'History Coverage End':['2026-01-31']})}
    assert historical_sku_prices(result,tx)=={'001':10.0}


def test_stock_zero_and_missing_are_distinct_and_infinite_lead_time_rejected():
    stock=pd.DataFrame({'product_key':['p','q'],'SKU':['001','002'],'Stock':[0.,np.nan], 'stock_as_of':['2026-02-01']*2,'match_status':['candidate']*2,'mapping_review_required':[False]*2,'stock_valid':[True]*2,'Supplier Lead Time':[7.,7.]})
    safe=_safe_inventory(stock,as_of='2026-02-01',max_stock_age_days=90)
    assert safe.SKU.tolist()==['001'] and safe.Stock.tolist()==[0.]
    stock.loc[0,'Supplier Lead Time']=np.inf
    with pytest.raises(ValueError,match='positive'): _safe_inventory(stock,as_of='2026-02-01',max_stock_age_days=90)


def test_missing_refund_file_is_not_confirmed_coverage(monkeypatch):
    import mca_refresh
    monkeypatch.setattr(mca_refresh,'load_evidence',lambda path: None)
    monkeypatch.setattr(mca_refresh.pd,'read_csv',lambda *a,**k:pd.DataFrame({'version':['pointer']}))
    assert mca_refresh.bundled_refund_inputs(using_bundled_baseline=True)=={}


def test_active_product_dimension_preserves_source_labels():
    prepared=pd.DataFrame({'product_key':['key'], 'Product Name':['Source'], 'Variation Name':['V'], 'standardized_product_name':['source'], 'standardized_variation_name':['v'], 'Parent SKU Reference No.':['P'], 'SKU Reference No.':['0001'], 'final_base_product_name':['Approved name'], 'final_category':['Approved category']})
    result=product_dimension_from_prepared(prepared)
    assert result.iloc[0]['SKU']=='0001' and result.iloc[0]['final_category']=='Approved category'


def test_display_period_totals_do_not_retrain_or_change_saved_horizon():
    from utils.forecast_table import forecast_period_units
    frame=forecasts()
    results={'forecast_output':frame}
    table=sku_forecast_table(results)
    assert forecast_period_units(results,table,'2026-02-02','2026-02-04').loc['001']==6
    assert forecast_period_units(results,table,'2026-02-01','2026-02-01').loc['001']==0
    with pytest.raises(ValueError): forecast_period_units(results,table,'2026-01-31','2026-02-04')
    assert table['7-Day Projected Units'].iloc[0]==21
    pd.testing.assert_frame_equal(frame,forecasts())
