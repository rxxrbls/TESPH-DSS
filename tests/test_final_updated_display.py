"""Non-production fixtures test display selection without requiring Streamlit."""
import pandas as pd
import pytest
from utils.filter_backend import sales_filter_rows, display_rows, search_rows
from utils.filter_identity import exact_product_rows, product_choices
from utils.release_presentation import (item_code, item_code_label, public_export,
    attach_verified_variation, recommendation_display_rows)
from utils.assessment_dates import assessment_context, current_decision_rows


def test_descriptive_date_category_search_status_combinations():
    tx = pd.DataFrame({'product_key':['a','a','b','c','d','e'], 'order_date':['2026-01-01','2026-01-31 23:59:00','2026-01-10','2026-01-11','2026-02-01','2026-01-14'],
        'final_category':['A','A','A','B','A','A'], 'final_base_product_name':['Cover','Cover','Cover','Cover','Cover','Toy'],
        'SKU Reference No.':['001','001','0010','002','003','004'], 'Quantity':[2,1,4,4,4,5],
        'Order Status':['Completed','Cancelled','Cancelled','Completed','Completed','Order Received']})
    original=tx.copy(deep=True); period=('2026-01-01','2026-01-31')
    # pandas version-independent timestamp coercion
    tx['order_date']=pd.to_datetime(tx['order_date'],format='mixed')
    original=tx.copy(deep=True)
    assert sales_filter_rows(tx,period,['A'],'cover','With Sales').product_key.tolist()==['a','a']
    assert sales_filter_rows(tx,period,['A'],'cover','Zero Sales').product_key.tolist()==['b']
    assert sales_filter_rows(tx,period,['A'],'004','With Sales').product_key.tolist()==['e']
    assert sales_filter_rows(tx,period,['B'],'cover').product_key.tolist()==['c']
    assert sales_filter_rows(tx,period,['A'],'not present').empty
    pd.testing.assert_frame_equal(tx,original)


@pytest.mark.parametrize('status_col,status', [('Stock-Out Risk','High'),('Recommendation','Replenish to target'),('Priority Level','High')])
def test_connected_display_scope_and_exact_keys_keep_saved_rank_and_quantity(status_col,status):
    frame=pd.DataFrame({'SKU':['001','0010','INTERNAL::prd_'+ 'a'*64,'other'],'Product':['Same','Same','Same','Other'], 'Category':['A','A','B','D'],status_col:[status,'Other',status,status], 'Priority Rank':[4,8,12,1], 'Recommended Quantity':[7,3,0,4]})
    original=frame.copy(deep=True)
    filtered=display_rows(frame,'Category',('A','B'),'A','001')
    filtered=filtered.loc[filtered[status_col].eq(status)]
    assert exact_product_rows(filtered,'SKU','001')['Priority Rank'].tolist()==[4]
    assert display_rows(frame,'Category',('A','B'),'D').empty
    assert display_rows(frame,'Category',('A','B'),'B','INTERNAL::').empty
    pd.testing.assert_frame_equal(frame,original)


def test_historical_recommendations_are_visible_but_never_current():
    context=assessment_context('2026-09-09','2026-04-25','2026-05-01',today='2026-11-26')
    rows=pd.DataFrame([{**context,'Product':'Cover','SKU':'001','Category':'A','Recommended Quantity':0}, {**context,'Product':'Toy','SKU':'002','Category':'B','Recommended Quantity':2}])
    selected,historical=recommendation_display_rows(rows,('2020-05-22','2026-04-24'),['A'],today='2026-11-26')
    assert historical and selected['SKU'].tolist()==['001'] and selected['Recommended Quantity'].tolist()==[0]
    assert current_decision_rows(rows,today='2026-11-26').empty
    assert recommendation_display_rows(rows,('2026-04-25','2026-05-01'),today='2026-11-26')[0].empty
    assert recommendation_display_rows(rows.assign(**{'Date Evidence Consistent':False}),today='2026-11-26')[0].empty
    assert recommendation_display_rows(rows.drop(columns='Stock Snapshot Date'),today='2026-11-26')[0].empty


def test_current_and_historical_not_mixed():
    now=assessment_context('2026-11-25','2026-11-26','2026-12-02',today='2026-11-26')
    old=assessment_context('2026-09-09','2026-04-25','2026-05-01',today='2026-11-26')
    f=pd.DataFrame([{**now,'Product':'A','Recommended Quantity':2}, {**old,'Product':'B','Recommended Quantity':3}])
    rows,historical=recommendation_display_rows(f,today='2026-11-26')
    assert not historical and rows.Product.tolist()==['A']


def test_identity_hiding_and_exact_selection_preserves_distinct_records():
    private='INTERNAL::prd_'+ 'b'*64
    f=pd.DataFrame({'SKU':[private,'INTERNAL::prd_'+'c'*64,'0001'], 'Product':['Cover','Cover','Cover'], 'Variation':['Large','Small','Blue'], 'Priority Rank':[3,4,5]})
    original=f.copy(deep=True)
    labels=product_choices(f,'SKU','Product','SKU')
    assert len(labels)==3 and len(set(labels.values()))==3 and all('INTERNAL::' not in x for x in labels.values())
    assert exact_product_rows(f,'SKU',private)['Priority Rank'].tolist()==[3]
    assert item_code('0001')=='0001' and item_code('NA')=='NA'
    assert item_code_label(private)=='Item code unavailable'
    assert item_code('0001',verified=False)=='Item code not verified'
    export=public_export(f.assign(**{'Product Key':['p1','p2','p3']}))
    assert export['Item Code'].tolist()==['Item code unavailable','Item code unavailable','0001']
    assert 'Product Key' not in export and private not in export.to_csv(index=False)
    pd.testing.assert_frame_equal(f,original)


def test_verified_variation_enrichment_only_uses_unique_accepted_pairs():
    f=pd.DataFrame({'SKU':['001','002','003'],'Product':['Cover']*3})
    m=pd.DataFrame({'SKU':['001','002','002','003'],'product_key':['a','b','c','d'],'active':[True,True,True,False]})
    tx=pd.DataFrame({'product_key':['a','b','c','d'],'standardized_variation_name':['Blue','Red','Green','Small']})
    out=attach_verified_variation(f,tx,m)
    assert out['Variation'].tolist()==['Blue','','']
    assert out['Display Product'].tolist()==['Cover / Blue','Cover','Cover']
    assert 'Variation' not in f


def test_unverified_mapping_is_not_exposed_as_verified_item_code():
    f=pd.DataFrame({'SKU':['004','005','INTERNAL::prd_'+'a'*64],'Product':['A','B','C'],'mapping_review_required':[True,False,False]})
    out=public_export(f)
    assert out['Item Code'].tolist()==['Item code not verified','005','Item code unavailable']
    assert 'Item code not verified' in product_choices(f,'SKU','Product','SKU')['004']
