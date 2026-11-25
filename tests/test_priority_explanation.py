import pandas as pd
from utils.priority_explanation import priority_reason
from three_criterion_mca import CRITERIA

def test_constant_zero_forecast_is_not_a_priority_reason():
    frame=pd.DataFrame({'Sales Velocity':[0,2], 'Forecasted Demand':[0,0], CRITERIA[2]:[0,0]})
    row={'Weighted Sales Velocity':0, 'Weighted Forecasted Demand':1/6,'Weighted '+CRITERIA[2]:1/6}
    reason=priority_reason(row,frame)
    assert 'no positive normalized contribution' in reason
    assert 'neutral 0.5' in reason
    assert 'largest contribution' not in reason

def test_variable_sales_explains_rank_and_constants_do_not():
    frame=pd.DataFrame({'Sales Velocity':[0,2], 'Forecasted Demand':[0,0], CRITERIA[2]:[0,0]})
    reason=priority_reason({'Weighted Sales Velocity':1/3},frame)
    assert 'comes from sales activity' in reason
    assert 'do not distinguish' in reason

def test_all_constant_scores_disclose_sku_tie_break():
    frame=pd.DataFrame({c:[0,0] for c in CRITERIA})
    assert 'equal scores are ordered by SKU' in priority_reason({},frame)
