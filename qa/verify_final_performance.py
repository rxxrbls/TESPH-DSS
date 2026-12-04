"""Offline math/serialization stress check of the six verified saved periods.

Run verify_saved_assessments.py first to establish runtime/input compatibility.
This script reads the checksum-verified packaged evidence; it is not a browser test.
"""
import argparse, json, sys, math, importlib.util, types, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if importlib.util.find_spec('streamlit') is None:
    st=types.ModuleType('streamlit'); st.session_state={}; st.cache_data=st.cache_resource=lambda **kw:lambda f:f;sys.modules['streamlit']=st
import numpy as np
import pandas as pd
from utils.historical_assessment_seed import _read_seed, SEED_DIR
from utils.recommendation_store import _decode_frame
from utils.filter_identity import product_choices, exact_product_rows
from utils.filter_backend import display_rows
from utils.display_export import cached_public_csv
from utils.release_presentation import public_export
from utils.restock_explain import recommendation_group,display_quantity
from methodology_config import REPLENISHMENT_CONFIG, FORECAST_HORIZON, STOCK_RISK_THRESHOLDS
from prescriptive_calculations import recommendation_action, classify_recommendation_priority
from utils.stock_diagnostics import _memory


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--original-choices',type=Path);args=parser.parse_args()
    old_choices=product_choices
    if args.original_choices:
        spec=importlib.util.spec_from_file_location('original_choices',args.original_choices);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);old_choices=mod.product_choices
    config=REPLENISHMENT_CONFIG; total=0; examples=[]; periods=[]
    for path in sorted(SEED_DIR.glob('*.json.gz')):
        seed=_read_seed(path);payload=json.loads(seed['payload']);tables={n:_decode_frame(v) for n,v in payload['tables'].items()}
        rec=tables['recommendation_results'];risk=tables['risk_results'];mca=tables['mca_results']; cutoff=payload['context']['Forecast Origin'];count=0
        for r in rec.to_dict('records'):
            d=float(r['Forecast Demand']);stock=r['Current Stock'];q=r['Recommended Quantity'];assert d>=0
            assert math.isclose(float(r['Forecast Daily Demand']),d/FORECAST_HORIZON,rel_tol=1e-12,abs_tol=1e-15)
            if pd.isna(stock):
                assert pd.isna(q) and r['Stock-Out Risk']=='Insufficient Stock Data' and recommendation_group(r)=='Review Needed';continue
            lead=int(r['Supplier Lead Time']);daily=d/FORECAST_HORIZON
            safety=math.ceil(daily*config.safety_stock_days);target=math.ceil(daily*(lead+config.review_period_days))+safety;qty=max(0,math.ceil(target-float(stock)))
            assert (safety,target,qty)==(r['Safety Stock'],r['Target Stock Level'],q)
            assert r['Recommendation']==recommendation_action(q,r['Stock-Out Risk'],r.get('Priority Level'))
            assert r['Recommendation Priority']==classify_recommendation_priority(q,r['Stock-Out Risk'],r.get('Priority Level'))
            if d>0:
                assert display_quantity(d)!='0';doi=stock/daily
                assert math.isclose(doi,r['Days of Inventory'],rel_tol=1e-12,abs_tol=1e-12)
                expected='Critical' if stock==0 else 'High' if doi<=lead else 'Medium' if doi<=lead*STOCK_RISK_THRESHOLDS.medium_buffer_multiplier else 'Low'
                assert r['Stock-Out Risk']==expected
            else: assert r['Stock-Out Risk']=='No Forecast Demand'
            if d>0 and qty>0 and len(examples)<2: examples.append(dict(cutoff=cutoff,demand=d,stock=float(stock),lead=lead,daily=daily,safety=safety,target=target,qty=qty,risk=r['Stock-Out Risk']))
            count+=1
        for criterion,direction in [('Sales Velocity','benefit'),('Forecasted Demand','benefit'),('Recorded Return/Refund Quantity Rate','cost')]:
            x=mca[criterion].astype(float); lo,hi=x.min(),x.max(); normalized=np.full(len(x),.5) if lo==hi else ((x-lo)/(hi-lo) if direction=='benefit' else (hi-x)/(hi-lo))
            np.testing.assert_allclose(normalized,mca['Normalized '+criterion],rtol=1e-12,atol=1e-12)
            np.testing.assert_allclose(np.asarray(normalized)/3,mca['Weighted '+criterion],rtol=1e-12,atol=1e-12)
        np.testing.assert_allclose(mca[['Weighted Sales Velocity','Weighted Forecasted Demand','Weighted Recorded Return/Refund Quantity Rate']].sum(axis=1),mca['SKU Priority Score'],rtol=1e-12,atol=1e-12)
        assert not rec['Operational Date Candidate'].any()
        total+=count;periods.append(dict(cutoff=cutoff,known_stock=count,missing_stock=len(rec)-count,ranked=len(mca),quantity=int(rec['Recommended Quantity'].sum())))
        if cutoff=='2022-08-03': stress_tables={n:tables[n] for n in ('risk_results','recommendation_results','mca_results')}
    print('FORMULAS',json.dumps({'known_stock_rows':total,'periods':periods,'examples':examples}),flush=True)
    # Identical repeated display workloads: category changes, exact product,
    # paginated row selection and full report serialization. No model invocation.
    result={}
    for mode in ('before','after'):
        session={'authenticated_username':'stress','active_dataset_id':'verified-fixture'}; timings=[]; rss=[]
        for i in range(100):
            t=time.perf_counter();name=list(stress_tables)[(i//5)%3];frame=stress_tables[name];cats=tuple(sorted(frame['Category'].unique()));cat='All Categories' if (i//15)%2==0 else cats[(i//15)%len(cats)]
            filtered=display_rows(frame,'Category',cats,cat)
            choices=(old_choices if mode=='before' else product_choices)(filtered,'SKU','Product','SKU')
            selected=next(iter(choices),None) if i%10==9 else None
            filtered=exact_product_rows(filtered,'SKU',selected)
            if mode=='before': report=public_export(filtered).to_csv(index=False).encode('utf-8-sig')
            else: report=cached_public_csv(session,name,filtered)
            assert len(filtered.iloc[:5])<=5 and report
            timings.append(time.perf_counter()-t)
            if i%10==0:rss.append(_memory()[0])
        result[mode]=dict(operations=len(timings),median_s=float(np.median(timings)),max_s=max(timings),rss_mib=rss,peak_mib=_memory()[1])
    print('STRESS',json.dumps(result),flush=True)
if __name__=='__main__':main()
