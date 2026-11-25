import pandas as pd
from prescriptive_calculations import calculate_stock_out_risk
from utils.search_suggestions import frame_options

def test_missing_stock_is_unknown_even_when_model_predicts_zero():
    forecasts = pd.DataFrame({'SKU': ['missing', 'known'], 'Forecast': [0., 0.]})
    inventory = pd.DataFrame({'SKU': ['known'], 'Current Stock': [0.]})
    risk = calculate_stock_out_risk(forecasts, inventory, item_columns=['SKU'],
        current_stock_column='Current Stock', forecast_horizon_days=7).set_index('SKU')
    assert risk.loc['missing', 'Stock-Out Risk'] == 'Insufficient Stock Data'
    assert pd.isna(risk.loc['missing', 'Risk Index'])
    assert risk.loc['known', 'Stock-Out Risk'] == 'No Forecast Demand'

def test_suggestions_keep_distinct_skus_and_do_not_invent_missing_identifiers():
    frame = pd.DataFrame({'Product': ['Cover', 'Cover', 'Fork'], 'SKU': ['A', 'B', None]})
    options = frame_options(frame)
    assert [o['term'] for o in options] == ['A', 'B', 'Fork']
    assert len(set(o['key'] for o in options)) == 3
    assert options[-1]['sku'] == ''
