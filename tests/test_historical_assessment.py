"""Synthetic regression checks; genuine-period verification is in qa/."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
import pandas as pd
import pytest
from test_week3_prescriptive_pipeline import _pipeline_inputs
from test_three_criterion_mca import inputs as refund_inputs
from utils.historical_assessment import calculate_assessment, get_assessment, evidence_for_cutoff
from utils.product_reference import product_reference, references, attach_references
from utils.release_presentation import item_code, public_export


def fixture():
    tx, _, fc, stock = _pipeline_inputs()
    tx['order_date'] = pd.to_datetime(['2026-06-30','2026-06-30'])
    fc['forecast_output']['Time'] = list(pd.date_range('2026-07-01',periods=7))*2
    fc['sku_mapping'] = pd.DataFrame({'SKU':['SKU-A','SKU-B'],'product_key':['P1','P2'],'Product':['Item A','Item B'],'Category':['A','B']})
    stock['stock_as_of'] = pd.Timestamp('2026-06-30')
    stock['SKU'] = ['OLD-1','OLD-2']
    meta={'stock_as_of':'2026-06-30','validation_status':'validated','stock_definition_status':'pending_client_confirmation','snapshot_id':'test'}
    return tx,fc,stock,meta


def test_date_aligned_zero_stock_and_missing_stock():
    tx,fc,stock,meta=fixture()
    out=calculate_assessment(tx,fc,'2026-06-30',stock.iloc[:1],meta,None)
    r=out['tables']['risk_results'].set_index('SKU'); q=out['tables']['recommendation_results'].set_index('SKU')
    assert r.loc['SKU-A','Stock-Out Risk']=='Critical'
    assert r.loc['SKU-A','Current Stock']==0
    assert q.loc['SKU-A','Recommended Quantity']>0
    assert r.loc['SKU-B','Stock-Out Risk']=='Insufficient Stock Data'
    assert pd.isna(q.loc['SKU-B','Recommended Quantity'])
    assert out['context']['Date Alignment'].startswith('Date-aligned')
    assert not r['Operational Date Candidate'].any()
    assert out['tables']['mca_results'].empty


def test_demand_only_preserves_expected_demand():
    tx,fc,stock,meta=fixture()
    out=calculate_assessment(tx,fc,'2026-06-30',None,None,None)
    r=out['tables']['risk_results']; q=out['tables']['recommendation_results']
    assert r['Forecast Demand'].sum()==84
    assert r['Stock-Out Risk'].eq('Insufficient Stock Data').all()
    assert q['Recommended Quantity'].isna().all()
    assert out['tables']['mca_results'].empty


def test_retroactive_refund_is_not_confirmed():
    tx,rr,_,cov=refund_inputs()
    subset,policy,note=evidence_for_cutoff((rr,cov),pd.Timestamp('2026-04-24'),pd.Timestamp('2026-04-01'))
    assert subset.iloc[0]['Return / Refund Status']=='Historical outcome unavailable at cutoff'
    assert 'not a point-in-time' in note
    assert evidence_for_cutoff((rr,replace(cov,established=False)),pd.Timestamp('2026-04-24'),pd.Timestamp('2026-04-01'))[1] is None
    rr['Refund Completed Time']='2026-04-25'
    assert evidence_for_cutoff((rr,cov),pd.Timestamp('2026-04-24'),pd.Timestamp('2026-04-01'))[0].iloc[0]['Return / Refund Status']=='Historical outcome unavailable at cutoff'
    rr['Return Creation Time']='2026-04-25'
    assert evidence_for_cutoff((rr,cov),pd.Timestamp('2026-04-24'),pd.Timestamp('2026-04-01'))[0].empty


def test_cache_concurrency_scope_and_invalidation(tmp_path):
    tx,fc,stock,meta=fixture(); calls=[]
    def provider(*a,**k):
        calls.append(1); return {'status':'ready','results':fc}
    args=dict(owner='a',dataset_id='d',categories=['A','B'],crosswalk=stock,metadata=meta,evidence=None,revision='1',cache_path=tmp_path/'assessment.db',forecast_provider=provider)
    def call(**kw): return get_assessment(tx,'2026-06-30',**(args|kw))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:call(),range(2)))
    assert sorted(r['cache'] for r in results)==['hit','miss'] and len(calls)==1
    assert call(owner='b')['cache']=='miss'
    assert call(revision='2')['cache']=='miss'
    changed=stock.copy(); changed.loc[0,'Stock']=50
    assert call(crosswalk=changed)['cache']=='miss'
    assert call()['cache']=='hit'
    assert len(calls)==4
    assert stock.loc[0,'Stock']==0


def test_product_reference_and_literal_identity():
    assert len(references(['p1','p2','p1']))==2
    assert product_reference('p1')==product_reference('p1')!=product_reference('p2')
    assert item_code(' 001 02 ')==' 001 02 '
    f=attach_references(pd.DataFrame({'SKU':['INTERNAL::x'],'product_key':['p1']}))
    exported=public_export(f)
    assert exported['Product Reference'].iloc[0]==product_reference('p1')
    assert 'product_key' not in exported and 'INTERNAL::' not in exported.to_csv()
