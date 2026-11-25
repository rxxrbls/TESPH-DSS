"""Read-only validation of genuine bundled data; writes aggregate audit only."""
import json, sys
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
from three_criterion_mca import RATE

def main():
 p=load_prepared_transactions(); print('loaded',len(p),flush=True)
 cfg=InventoryConfig(source_path=CURRENT_INVENTORY_SOURCE,stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True)
 stock=load_current_inventory(cfg); assert validate_current_inventory(stock,cfg)['valid']
 cross=build_inventory_crosswalk(stock,load_final_table('dim_product'),cfg)
 mapping,audit=build_sku_mapping_from_stock_upload(p,cross,stock_as_of=cfg.stock_as_of,as_of=cfg.stock_as_of,max_stock_age_days=30)
 print('mapping',int(mapping.active.sum()),flush=True)
 f=run_forecasting_pipeline(p,mapping=mapping,coverage_end='2026-04-24'); print('forecast complete',flush=True)
 a=run_analytics_pipeline(p,coverage_end='2026-04-24'); print('analytics complete',flush=True)
 r=run_prescriptive_pipeline(p,a,f,cross,as_of=cfg.stock_as_of,max_stock_age_days=30); print('prescriptive complete',flush=True)
 sel=selected_categories(build_category_eligibility(p,coverage_end='2026-04-24')); assert sel==selected_categories(f['category_eligibility']); out=f['forecast_output']; assert set(out.Category)<=sel; assert out.groupby('SKU').size().eq(7).all(); assert pd.to_datetime(out.Time).min()==pd.Timestamp('2026-04-25'); assert pd.to_datetime(out.Time).max()==pd.Timestamp('2026-05-01'); assert np.isfinite(out.Forecast).all() and out.Forecast.ge(0).all()
 for key in ['risk_results','recommendation_results','mca_audit']:
    assert set(r[key].Category.dropna())<=sel
 assert r['mca_results'].empty and r['mca_audit'][RATE].isna().all()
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
 (ROOT/'audit_reports/10_real_data_results.json').write_text(json.dumps(report,indent=2,default=str));print(json.dumps(report,indent=2,default=str),flush=True)
if __name__=='__main__': main()
