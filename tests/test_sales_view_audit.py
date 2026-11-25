import pandas as pd
from utils.sales_view import build_sales_view, movement_window, rate_label, label_variations
from test_week3_prescriptive_pipeline import _pipeline_inputs

def history():
    base=_pipeline_inputs()[0]
    parts=[]
    for month in range(1,5):
        frame=base.copy();frame['order_date']=pd.Timestamp(2026,month,15)
        frame['Order ID']=frame['Order ID']+str(month);parts.append(frame)
    return pd.concat(parts,ignore_index=True)

def test_filtered_movement_uses_selected_endpoint_and_complete_history():
    tx=history();selected=tx.loc[tx.order_date.eq('2026-04-15') & tx.product_key.eq('P1')]
    result=build_sales_view(tx,selected,'2026-04-24')
    movement=result['movement_classified']
    assert movement['Product Key'].tolist()==['P1']
    assert movement['Recent Demand'].tolist()==[15]
    assert movement['Movement Classification'].tolist()==['Fast Moving']
    assert result['sales_summary'].iloc[0]['Gross Demand']==5
    assert result['products_for_review']['Product Key'].isin(movement['Product Key']).all()

def test_earlier_endpoint_excludes_future_demand_from_movement():
    tx=history();selected=tx.loc[tx.order_date.eq('2026-02-15')]
    result=build_sales_view(tx,selected,'2026-02-20')
    assert set(result['movement_classified']['Movement Classification'])=={'Slow Moving'}
    assert movement_window('2026-02-20')=='Nov 2025 - Jan 2026'

def test_small_nonzero_rate_is_not_displayed_as_zero():
    assert rate_label(223/637356)=='0.035%'
    assert rate_label(0)=='0.0%'
    assert rate_label(.147)=='14.7%'
    assert rate_label(.0000001)=='<0.001%'

def test_variation_labels_do_not_mutate_source_and_mark_missing_skus():
    frame=pd.DataFrame({'Product':['Cover','Cover'],'SKU':[None,None],'Product Key':['a','b']})
    tx=pd.DataFrame({'product_key':['a','b'],'Variation Name':['Blue','Red']})
    result=label_variations(frame,tx)
    assert result.Product.tolist()==['Cover / Blue','Cover / Red']
    assert result.SKU.tolist()==['Not recorded','Not recorded']
    assert frame.Product.tolist()==['Cover','Cover']
