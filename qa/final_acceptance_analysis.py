"""Reproduce zero-demand analysis from bundled genuine data; no database writes."""
import sys,json,tempfile
from pathlib import Path
import pandas as pd,numpy as np
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from etl import load_prepared_transactions,load_final_table
from etl_config import InventoryConfig,CURRENT_INVENTORY_SOURCE
from etl_inventory import load_current_inventory,build_inventory_crosswalk
from prescriptive_pipeline import build_sku_mapping_from_stock_upload,run_prescriptive_pipeline
from forecasting_pipeline import run_forecasting_pipeline
from analytics_pipeline import run_analytics_pipeline
from analytics_calculations import prepare_transactions
from forecasting_calculations import forecast_values
from mca_refresh import bundled_refund_inputs
from unittest.mock import patch

def main():
    tx=load_prepared_transactions(); p=prepare_transactions(tx); cutoff=p.Time.max().normalize(); print('loaded',len(p),cutoff,flush=True)
    cfg=InventoryConfig(source_path=CURRENT_INVENTORY_SOURCE,stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True)
    stock=load_current_inventory(cfg); dim=load_final_table('dim_product'); cross=build_inventory_crosswalk(stock,dim,cfg)
    mapping,review=build_sku_mapping_from_stock_upload(tx,cross,stock_as_of=cfg.stock_as_of,as_of=cfg.stock_as_of,max_stock_age_days=30)
    qty=pd.to_numeric(stock.Stock); print('mapping',cross.match_status.value_counts().to_dict(),'stock max',qty.max(),flush=True)
    f=run_forecasting_pipeline(tx,mapping=mapping,coverage_end=cutoff); print('forecast complete',flush=True)
    out=f['forecast_output']; hist=f['sku_dataset']; elig=out.SKU.unique(); hist=hist.loc[hist.SKU.isin(elig)]; assert hist.groupby('SKU').Time.max().eq(cutoff).all()
    actual=p.merge(mapping.loc[mapping.active,['product_key','SKU']],left_on='Product Key',right_on='product_key',suffixes=('_source',''),validate='many_to_one'); actual=actual.loc[actual.SKU.isin(elig)]
    expected=actual.groupby(['SKU','Time'])['Gross Demand'].sum(); observed=hist.set_index(['SKU','Time']).Demand
    np.testing.assert_allclose(observed,expected.reindex(observed.index,fill_value=0)); assert expected.index.isin(observed.index).all()
    samples=[]
    for sku,g in hist.groupby('SKU'):
        g=g.sort_values('Time'); v=g.Demand.to_numpy(float); ff=out.loc[out.SKU.eq(sku)].sort_values('Time'); row=ff.iloc[0]; method=row.Method
        raw=forecast_values(v,method,7,window=int(row['MA Window']) if pd.notna(row['MA Window']) else 3,alpha=float(row['ES Alpha']) if pd.notna(row['ES Alpha']) else .5)
        unclipped=raw
        if method=='Linear Regression':
            slope,intercept=np.polyfit(np.arange(len(v),dtype=float),v,1); unclipped=intercept+slope*np.arange(len(v),len(v)+7)
        final=ff.Forecast.to_numpy(float); np.testing.assert_allclose(final,np.where(np.abs(raw)<1e-6,0,raw),atol=1e-12)
        last=g.loc[g.Demand.gt(0),'Time'].max(); samples.append({'sku':str(sku),'product':str(row.Product),'category':str(row.Category),'method':method,'days':len(v),'training_start':str(g.Time.min().date()),'last_positive':str(last.date()) if pd.notna(last) else None,'days_since_positive':int((cutoff-last).days) if pd.notna(last) else None,'lifetime_units':float(v.sum()),'last_7':float(v[-7:].sum()),'last_30':float(v[-30:].sum()),'last_90':float(v[-90:].sum()),'positive_days':int((v>0).sum()),'window':None if pd.isna(row['MA Window']) else int(row['MA Window']),'alpha':None if pd.isna(row['ES Alpha']) else float(row['ES Alpha']),'raw_before_clip':unclipped.tolist(),'after_clip':raw.tolist(),'saved':final.tolist(),'adjusted_mape':float(row.MAPE),'rmse':float(row.RMSE),'last_14_daily':v[-14:].tolist()})
    ss=pd.DataFrame(samples); print('latest demand',ss.last_positive.dropna().max(),'recent',ss[['last_7','last_30','last_90']].sum().to_dict(),flush=True)
    top=ss.sort_values('lifetime_units',ascending=False); recent=ss.sort_values(['days_since_positive','lifetime_units'],ascending=[True,False]); picked=list(dict.fromkeys([top.iloc[0].sku,recent.iloc[0].sku,ss.sort_values('days_since_positive',ascending=False).iloc[0].sku,*[ss.loc[ss.method.eq(m)].iloc[0].sku for m in ss.method.unique()]]))
    sel=set(out.Category); positive=p.loc[p['Gross Demand'].gt(0)]
    report={'cutoff':str(cutoff.date()),'last_positive_all_categories':str(positive.Time.max().date()),'all_sales_last_30':float(p.loc[p.Time.gt(cutoff-pd.Timedelta(days=30)),'Gross Demand'].sum()),'eligible_skus':len(elig),'forecast_rows':len(out),'methods':ss.method.value_counts().to_dict(),'recent_positive_skus':{str(n):int(ss[f'last_{n}'].gt(0).sum()) for n in (7,30,90)},'recent_total_units':{str(n):float(ss[f'last_{n}'].sum()) for n in (7,30,90)},'last_eligible_positive':ss.last_positive.dropna().max(),'eligible_lifetime_units':float(hist.Demand.sum()),'raw_positive_below_epsilon_skus':sum(any(0<x<1e-6 for x in s['after_clip']) for s in samples),'raw_negative_lr_skus':sum(any(x<0 for x in s['raw_before_clip']) for s in samples),'positive_saved_skus':int(out.groupby('SKU').Forecast.sum().gt(0).sum()),'examples':[s for s in samples if s['sku'] in picked],'mapping':{'counts':cross.match_status.value_counts().to_dict(),'reasons_nonexclusive':cross.review_reasons.str.split(' | ',regex=False).explode().value_counts().to_dict(),'methods':{str(k):int(v) for k,v in cross.groupby(['match_status','match_method']).size().to_dict().items()},'active_category_counts':mapping.loc[mapping.active].Category.value_counts().to_dict(),'accepted_outside_scope':int((mapping.active & ~mapping.Category.isin(sel)).sum()),'stock_total':int(qty.sum()),'stock_max':int(qty.max()),'stock_quantiles':{str(k):float(v) for k,v in qty.quantile([.5,.9,.95,.99,1]).items()},'stock_ge_9999':int(qty.ge(9999).sum()),'largest_stock_frequencies':{str(k):int(v) for k,v in qty.value_counts().head(10).items()},'inventory_columns':list(stock.columns),'dimension_columns':list(dim.columns)}}
    # Independently examine selected rolling holdouts and deterministic ties.
    selected_detail=f['validation_detail'].merge(f['best_methods'][['SKU','Method']],on=['SKU','Method'],validate='many_to_one')
    report['selected_holdout_observations']=len(selected_detail)
    report['selected_holdout_nonzero_actuals']=int(selected_detail.Actual.ne(0).sum())
    report['selected_holdout_origin_min']=str(pd.to_datetime(selected_detail.Origin).min().date())
    report['selected_holdout_origin_max']=str(pd.to_datetime(selected_detail.Origin).max().date())
    assert (pd.to_datetime(selected_detail.Origin)<pd.to_datetime(selected_detail.Time)).all()
    assert pd.to_datetime(selected_detail.Time).max()<=cutoff
    report['selected_zero_metrics']=int((f['best_methods'].MAPE.eq(0)&f['best_methods'].RMSE.eq(0)).sum())
    report['history_product_days']=len(hist)
    report['historical_positive_skus']=int(ss.lifetime_units.gt(0).sum())
    report['scope']=sorted(sel)
    report['forecast_period']=[str(pd.to_datetime(out.Time).min().date()),str(pd.to_datetime(out.Time).max().date())]
    report['all_status_april_counts']=p.loc[p.Time.ge('2026-04-01'),'Order Status'].value_counts().to_dict()
    path=ROOT/'audit_reports/31_acceptance_analysis.json'; path.write_text(json.dumps(report,indent=2,default=str)); print('forecast evidence written',flush=True)
    a=run_analytics_pipeline(tx,coverage_end=cutoff)
    with tempfile.TemporaryDirectory() as tmp, patch('mca_refresh.review_path',return_value=Path(tmp)/'review.db'):
        inputs=bundled_refund_inputs(using_bundled_baseline=True)
        r=run_prescriptive_pipeline(tx,a,f,cross,as_of=cfg.stock_as_of,max_stock_age_days=30,mca_return_snapshot=inputs['snapshot'],mca_coverage=inputs['coverage'])
    from utils.assessment_dates import current_decision_rows
    from utils.filter_identity import exact_product_rows
    from three_criterion_mca import CRITERIA
    for key in ('risk_results','recommendation_results','mca_results','mca_audit'):
        assert current_decision_rows(r[key],today='2026-09-09').empty
        assert r[key]['Date Alignment'].str.contains('Historical comparison').all()
    ranks=r['mca_results']; np.testing.assert_allclose(ranks['Normalized Forecasted Demand'],.5)
    np.testing.assert_allclose(ranks['Weighted Forecasted Demand'],1/6)
    np.testing.assert_allclose(ranks['SKU Priority Score'],ranks[['Weighted '+c for c in CRITERIA]].sum(axis=1))
    pick=ranks.iloc[-1]; filtered=exact_product_rows(ranks,'SKU',pick.SKU)
    assert len(filtered)==1 and filtered.iloc[0]['Priority Rank']==pick['Priority Rank']
    report['date_alignment']={k:str(r['risk_results'].iloc[0][k]) for k in ('Stock Snapshot Date','Forecast Origin','Forecast Start','Forecast End','Assessment As Of','Date Alignment','Operational Date Candidate')}
    report['current_operational_rows']=len(current_decision_rows(r['risk_results'],today='2026-09-09'))
    report['mca_constant_normalization']=float(ranks['Normalized Forecasted Demand'].iloc[0])
    report['mca_constant_weighted_contribution']=float(ranks['Weighted Forecasted Demand'].iloc[0])
    report['mca_priority_counts']=ranks['Priority Level'].value_counts().to_dict()
    report['restock_quantity_sum']=float(r['recommendation_results']['Recommended Quantity'].sum())
    report.update(risk_counts=r['risk_results']['Stock-Out Risk'].value_counts().to_dict(),recommendation_counts=r['recommendation_results'].Recommendation.value_counts().to_dict(),ranked=len(r['mca_results']),mca_demand_values=r['mca_results']['Forecasted Demand'].nunique()); path.write_text(json.dumps(report,indent=2,default=str)); print('prescriptive complete',flush=True)
if __name__=='__main__':main()
