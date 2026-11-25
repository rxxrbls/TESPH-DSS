"""Read-only validation of genuine bundled data; writes aggregate audit only."""
import json, sys, tempfile, hashlib
from pathlib import Path
import pandas as pd, numpy as np
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from etl import load_prepared_transactions,load_final_table
from etl_config import InventoryConfig,CURRENT_INVENTORY_SOURCE
from etl_inventory import load_current_inventory,build_inventory_crosswalk,validate_current_inventory
from prescriptive_pipeline import build_sku_mapping_from_stock_upload,run_prescriptive_pipeline
from forecasting_pipeline import run_forecasting_pipeline
from analytics_pipeline import run_analytics_pipeline
from category_scope import build_category_eligibility,selected_categories
from three_criterion_mca import RATE, CRITERIA, DIRECTIONS, fingerprint
from mca_refresh import bundled_refund_inputs, refresh_connected
from return_refund_store import load_evidence, load_persisted_outputs, invalidate_outputs, load_upload_summary
from unittest.mock import patch
from utils.filter_identity import exact_product_rows
from analytics_calculations import prepare_transactions

def main():
 p=load_prepared_transactions(); print('loaded',len(p),flush=True)
 cfg=InventoryConfig(source_path=CURRENT_INVENTORY_SOURCE,stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True)
 stock=load_current_inventory(cfg); assert validate_current_inventory(stock,cfg)['valid']
 cross=build_inventory_crosswalk(stock,load_final_table('dim_product'),cfg)
 mapping,audit=build_sku_mapping_from_stock_upload(p,cross,stock_as_of=cfg.stock_as_of,as_of=cfg.stock_as_of,max_stock_age_days=30)
 print('mapping',int(mapping.active.sum()),flush=True)
 f=run_forecasting_pipeline(p,mapping=mapping,coverage_end='2026-04-24'); print('forecast complete',flush=True)
 a=run_analytics_pipeline(p,coverage_end='2026-04-24'); print('analytics complete',flush=True)
 temp=tempfile.TemporaryDirectory(); db=Path(temp.name)/'review.db'
 with patch('mca_refresh.review_path',return_value=db):
    inputs=bundled_refund_inputs(using_bundled_baseline=True); assert inputs and not bundled_refund_inputs(using_bundled_baseline=False)
 snapshot=inputs['snapshot']; assert len(snapshot)==3705 and snapshot['Return ID'].nunique()==2839
 r=refresh_connected(p,a,f,cross,store_path=db,as_of=cfg.stock_as_of,max_stock_age_days=30,**inputs); print('connected MCA complete',flush=True)
 sel=selected_categories(build_category_eligibility(p,coverage_end='2026-04-24')); assert sel==selected_categories(f['category_eligibility']); out=f['forecast_output']; assert set(out.Category)<=sel; assert out.groupby('SKU').size().eq(7).all(); assert pd.to_datetime(out.Time).min()==pd.Timestamp('2026-04-25'); assert pd.to_datetime(out.Time).max()==pd.Timestamp('2026-05-01'); assert np.isfinite(out.Forecast).all() and out.Forecast.ge(0).all()
 for key in ['risk_results','recommendation_results','mca_audit']:
    assert set(r[key].Category.dropna())<=sel
 rank=r['mca_results']; audit=r['mca_audit']; review=r['return_request_review']; assert len(review)==len(snapshot) and review.ordered_units.notna().all()
 print('review',review['Review Decision'].value_counts().to_dict(),'ranked',len(rank),flush=True)
 assert len(rank)>0 and set(rank.SKU)==set(audit.loc[audit['MCA Eligible'],'SKU'])
 tx=prepare_transactions(p); denom=tx.groupby('Product Key')['Gross Demand'].sum(); counted=review.loc[review['Review Decision'].eq('Counted')].groupby('product_key')['Recorded Units'].sum()
 keys=audit.SKU.map(mapping.loc[mapping.active].set_index('SKU')['product_key']); assert keys.notna().all()
 np.testing.assert_allclose(audit['Eligible Ordered Units'],keys.map(denom).fillna(0)); np.testing.assert_allclose(audit['Recorded Refunded Units'],keys.map(counted).fillna(0))
 eligible=audit.loc[audit['MCA Eligible']]; np.testing.assert_allclose(eligible[RATE],100*eligible['Recorded Refunded Units']/eligible['Eligible Ordered Units'])
 for c in CRITERIA:
    x=rank[c]; lo=x.min(); hi=x.max(); norm=np.full(len(x),.5) if lo==hi else ((x-lo)/(hi-lo) if DIRECTIONS[c]=='benefit' else (hi-x)/(hi-lo))
    np.testing.assert_allclose(rank['Normalized '+c],norm); np.testing.assert_allclose(rank['Weighted '+c],np.asarray(norm)/3)
 np.testing.assert_allclose(rank['SKU Priority Score'],rank[['Weighted '+c for c in CRITERIA]].sum(axis=1))
 assert rank.sort_values(['SKU Priority Score','SKU'],ascending=[False,True])['Priority Rank'].tolist()==list(range(1,len(rank)+1))
 enriched=rank.merge(audit[['SKU','Category']],on='SKU',validate='one_to_one'); old=enriched.copy(deep=True); chosen=enriched.iloc[-1]
 filtered=exact_product_rows(enriched.loc[enriched.Category.eq(chosen.Category)&enriched['Priority Level'].eq(chosen['Priority Level'])],'SKU',chosen.SKU)
 assert len(filtered)==1 and filtered.iloc[0]['Priority Rank']==chosen['Priority Rank'] and filtered.iloc[0]['SKU Priority Score']==chosen['SKU Priority Score']; pd.testing.assert_frame_equal(enriched,old)
 stored,policy=load_evidence(db); assert fingerprint(stored[snapshot.columns])==fingerprint(snapshot) and policy['established']
 persisted=load_persisted_outputs(db); assert persisted is not None; pd.testing.assert_frame_equal(persisted['mca_results'],rank,check_dtype=False,atol=1e-12)
 with patch('mca_refresh.review_path',return_value=db): assert not bundled_refund_inputs(using_bundled_baseline=True)
 summary=load_upload_summary(db); invalidate_outputs(db); assert load_persisted_outputs(db) is None and load_evidence(db) is not None
 assert set(r['mca_results'].SKU)<=set(r['mca_audit'].SKU)
 risk=r['risk_results']; rec=r['recommendation_results']; assert rec['Current Stock'].notna().all(); assert rec['Recommended Quantity'].ge(0).all()
 assert set(a['product_performance'].Category)==set(p.final_category)
 from utils.forecast_table import sku_forecast_table,forecast_period_units
 table=sku_forecast_table(f); print('display accepted',len(table),'of',out.SKU.nunique(),'SKU forecasts',out.drop_duplicates('SKU').Method.value_counts().to_dict(),flush=True); assert len(table)==out.SKU.nunique()
 before=table.copy(deep=True); subset=table.loc[table.Category.eq(sorted(sel)[0])]
 totals=forecast_period_units(f,subset,'2026-04-26','2026-04-28'); expected=out.loc[out.SKU.isin(subset.SKU)&pd.to_datetime(out.Time).between('2026-04-26','2026-04-28')].groupby('SKU').Forecast.sum()
 pd.testing.assert_series_equal(totals,expected); pd.testing.assert_frame_equal(before,table)
 expected_horizon=out.groupby('SKU').Forecast.sum(); np.testing.assert_allclose(risk.set_index('SKU')['Forecast Demand'].sort_index(),expected_horizon.sort_index())
 np.testing.assert_allclose(rec.set_index('SKU')['Forecast Demand'].sort_index(),expected_horizon.reindex(rec.SKU).sort_index())
 report={'scope':sorted(sel),'active_mapping':int(mapping.active.sum()),'forecast_skus':int(out.SKU.nunique()),'forecast_rows':len(out),'methods':out.drop_duplicates('SKU').Method.value_counts().to_dict(),'forecast_dates':[str(pd.to_datetime(out.Time).min().date()),str(pd.to_datetime(out.Time).max().date())],'risk_counts':risk['Stock-Out Risk'].value_counts().to_dict(),'risk_rows':len(risk),'risk_missing_stock':int(risk['Current Stock'].isna().sum()),'risk_zero_stock':int(risk['Current Stock'].eq(0).sum()),'recommendation_rows':len(rec),'recommendation_counts':rec.Recommendation.value_counts().to_dict() if 'Recommendation' in rec else {},'mca_audit_rows':len(r['mca_audit']),'mca_ranked':len(r['mca_results']),'eligibility':f['eligibility'].Reason.value_counts().to_dict(),'descriptive_categories':int(a['product_performance'].Category.nunique()),'sales_summary':a['sales_summary'].to_dict('records')}
 report.update({'refund_sha256':hashlib.sha256((ROOT/'prepared_return_refund_backend.csv').read_bytes()).hexdigest(),'refund_rows':len(snapshot),'refund_ids':int(snapshot['Return ID'].nunique()),'refund_orders':int(snapshot['Order ID'].nunique()),'refund_product_keys':int(snapshot.product_key.nunique()),'refund_columns':list(snapshot.columns),'refund_missing_by_column':snapshot.eq('').sum().to_dict(),'refund_source_statuses':snapshot['Return / Refund Status'].value_counts().to_dict(),'review_decisions':review['Review Decision'].value_counts().to_dict(),'review_reasons':review['Review Reason'].value_counts().to_dict(),'counted_units':float(counted.sum()),'unmatched_sales_lines':int(review.ordered_units.isna().sum()),'mca_review_status':audit['Return Review Status'].value_counts().to_dict(),'mca_priority_levels':rank['Priority Level'].value_counts().to_dict(),'mca_criterion_unique':{c:int(rank[c].nunique()) for c in CRITERIA},'mca_criterion_ranges':{c:[float(rank[c].min()),float(rank[c].max())] for c in CRITERIA},'mca_zero_refund_rates':int(rank[RATE].eq(0).sum()),'mca_positive_refund_rates':int(rank[RATE].gt(0).sum()),'mca_score_range':[float(rank['SKU Priority Score'].min()),float(rank['SKU Priority Score'].max())],'rank_filter_preserved':True,'persisted_ranking_roundtrip':True,'sales_invalidation':True,'upload_summary_status':summary['status']})
 temp.cleanup()
 (ROOT/'audit_reports/23_refund_real_data_results.json').write_text(json.dumps(report,indent=2,default=str));print(json.dumps(report,indent=2,default=str),flush=True)
if __name__=='__main__': main()
