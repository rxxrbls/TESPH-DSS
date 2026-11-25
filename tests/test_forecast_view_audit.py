import pandas as pd
from utils.forecast_view import historical_sku_prices,reliability_by_sku

def test_prices_follow_governed_variation_and_quantity_weighted_completed_revenue():
 tx=pd.DataFrame({'product_key':['a','a','b','a','a'],'Quantity':[1,3,1,100,100],
 'Total Buyer Payment':[10,60,1000,90000,90000],
 'Order Status':['Completed','Order Received','Completed','Delivered',None],
 'order_date':['2026-01-01']*5,'is_completed':[True]*5})
 results={'sku_mapping':pd.DataFrame({'SKU':['A','B'],'product_key':['a','b']})}
 assert historical_sku_prices(results,tx)=={'A':17.5,'B':1000}

def test_reliability_uses_percent_units_selected_method_and_per_sku_actuals():
 results={'validation_metrics':pd.DataFrame({'SKU':['a','a','b'],'Method':['Chosen','Other','Chosen'],'MAPE':[5,99,0]}),
 'best_methods':pd.DataFrame({'SKU':['a','b'],'Method':['Chosen','Chosen']}),
 'validation_detail':pd.DataFrame({'SKU':['a','a','b'],'Method':['Chosen','Other','Chosen'],'Actual':[10,10,0]})}
 assert reliability_by_sku(results)=={'a':95}

def test_missing_governed_mapping_never_borrows_a_same_name_price():
 tx=pd.DataFrame({'Product':['Same'],'Deal Price':[100]})
 assert historical_sku_prices({},tx)=={}


def test_regeneration_does_not_replace_saved_results_when_calculation_fails(monkeypatch):
    import pytest
    from utils.forecast_view import regenerate_forecast
    from utils import state
    monkeypatch.setattr(state,'get_prepared_transactions',lambda:pd.DataFrame({'x':[1]}))
    monkeypatch.setattr(state,'get_inventory_crosswalk',lambda:pd.DataFrame({'SKU':['A']}))
    monkeypatch.setattr(state,'get_inventory_snapshot_metadata',lambda:{'stock_as_of':'2026-09-09'})
    monkeypatch.setattr('prescriptive_pipeline.build_sku_mapping_from_stock_upload',lambda *a,**k:(pd.DataFrame({'SKU':['A']}),pd.DataFrame()))
    def failed(*a,**k):raise ValueError('incomplete source')
    monkeypatch.setattr('forecasting_pipeline.run_forecasting_pipeline',failed)
    published=[]
    monkeypatch.setattr(state,'set_forecast_results',lambda *a,**k:published.append(a))
    monkeypatch.setattr(state,'set_prescriptive_results',lambda *a,**k:published.append(a))
    with pytest.raises(ValueError,match='incomplete source'):regenerate_forecast()
    assert not published
