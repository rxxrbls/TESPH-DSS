"""Genuine-data historical verification, in disposable stores; no official writes."""
from pathlib import Path
import sys, tempfile, time, json, importlib.util, types, functools, argparse, gzip, sqlite3
from hashlib import sha256
try:
    import resource
except ImportError:
    resource = None
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
shim=importlib.util.find_spec('streamlit') is None
if shim:
    st=types.ModuleType('streamlit'); st.session_state={}; st.cache_data=st.cache_resource=lambda **kw:lambda f:f
    sys.modules['streamlit']=st
else: import streamlit as st
from runtime_data_store import load_active_state
from utils import inventory_store, historical_forecast_cache as hfc
from utils.historical_assessment import get_assessment
from utils.forecast_execution import forecast_data_revision
from category_scope import build_category_eligibility,selected_categories
from mca_refresh import bundled_refund_inputs
import pandas as pd

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cutoff',action='append',help='Override the default six verification cutoffs')
    parser.add_argument('--write-precomputed',action='store_true',help='Write verified bundled-baseline seeds after numerical round-trip checks')
    options=parser.parse_args()
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        root=Path(directory); db=root/'inventory.db'
        rt=load_active_state(db_path=root/'sales.db'); tx=rt.transactions
        owner='historical-verification'; st.session_state.update(authenticated_username=owner,active_dataset_id=rt.dataset_id)
        stock=inventory_store.initialize_bundled_stock(owner,rt.dataset_id,using_bundled_baseline=True,db_path=db)
        bundle=inventory_store.load_active_inventory_snapshot(owner,rt.dataset_id,db_path=db)
        st.session_state['inventory_snapshot_id']=stock['snapshot_id']
        refunds=bundled_refund_inputs(using_bundled_baseline=True)
        assert refunds,'Bundled evidence not available in isolated environment'
        # Match the actual runtime's committed evidence representation, not the
        # pre-serialization source DataFrame. Isolated store only.
        from return_refund_store import refresh_batch, load_evidence
        refund_db=root/'refund.db'
        refresh_batch(refund_db,batch_type='return_refund',snapshot=refunds['snapshot'],coverage=refunds['coverage'],calculate=lambda *_:{'return_request_review':pd.DataFrame()})
        evidence=load_evidence(refund_db)
        assert evidence is not None
        cats=selected_categories(build_category_eligibility(tx)); revision=forecast_data_revision(tx)
        for name in ('_load_db_cached','_save_db_cached'):
            stack.enter_context(patch.object(hfc,name,functools.partial(getattr(hfc,name),db_path=root/'forecasts.db')))
        print('DATA',len(tx),tx.shape,stock['inventory_rows'],sorted(cats),'stock',stock['stock_as_of'],'shim',shim,flush=True)
        args=dict(owner=owner,dataset_id=rt.dataset_id,categories=cats,crosswalk=bundle['crosswalk'],metadata=stock,evidence=evidence,revision=revision,cache_path=root/'assessments.db')
        summaries=[]
        for cutoff in options.cutoff or ('2025-12-31','2026-01-31','2026-02-28','2026-03-31','2026-04-24','2022-08-03'):
            t=time.perf_counter(); result=get_assessment(tx,cutoff,**args); cold=time.perf_counter()-t
            r=result['tables']['risk_results']; m=result['tables']['mca_results']; a=result['tables']['mca_audit']; q=result['tables']['recommendation_results']
            assert r['SKU'].is_unique and q['SKU'].is_unique and m['SKU'].is_unique
            assert not r['Operational Date Candidate'].any() and not q['Operational Date Candidate'].any()
            assert r.loc[r['Current Stock'].isna(),'Stock-Out Risk'].eq('Insufficient Stock Data').all()
            assert q.loc[q['Current Stock'].isna(),'Recommended Quantity'].isna().all()
            t=time.perf_counter(); warm=get_assessment(tx,cutoff,**args); elapsed=time.perf_counter()-t
            assert warm['cache']=='hit'
            for name in result['tables']:
                left=result['tables'][name].reset_index(drop=True); right=warm['tables'][name].reset_index(drop=True)
                assert list(left.columns)==list(right.columns) and left.shape==right.shape
                for col in left:
                    assert left[col].isna().equals(right[col].isna()), (name,col,'missingness')
                    mask=left[col].notna()
                    pd.testing.assert_series_equal(left.loc[mask,col],right.loc[mask,col],check_dtype=False,check_exact=True)
            summary={'cutoff':cutoff,'context':result['context'],'eligible':len(r),'units':float(r['Forecast Demand'].sum()),'positive_demand':int(r['Forecast Demand'].gt(0).sum()),'risk':r['Stock-Out Risk'].value_counts().to_dict(),'ranked':len(m),'excluded':len(a)-len(m),'priority':m['Priority Level'].value_counts().to_dict(),'positive_qty':int(q['Recommended Quantity'].gt(0).sum()),'qty':float(q['Recommended Quantity'].sum()),'missing_stock':int(q['Current Stock'].isna().sum()),'cold_s':cold,'warm_s':elapsed,'peak_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024 if resource else None}
            summaries.append(summary); print(json.dumps(summary,default=str),flush=True)
            if options.write_precomputed:
                from utils.historical_assessment_seed import input_signature, SEED_DIR, get_prepared_assessment
                with sqlite3.connect(root/'assessments.db') as conn:
                    payload=conn.execute('SELECT payload FROM assessments WHERE key=?',(result['key'],)).fetchone()[0]
                with sqlite3.connect(root/'forecasts.db') as conn:
                    forecasts=conn.execute("SELECT display_payload FROM historical_forecast_cache WHERE cutoff_date=? AND status='ready'",(cutoff,)).fetchall()
                assert len(forecasts)==1
                fc=forecasts[0][0]
                signature=input_signature(dataset_id=rt.dataset_id,revision=revision,categories=cats,crosswalk=bundle['crosswalk'],metadata=stock,evidence=evidence,cutoff=cutoff)
                seed={'input_signature':signature,'payload_sha256':sha256(payload.encode()).hexdigest(),'payload':payload,'historical_forecast_display_payload':fc,'forecast_payload_sha256':sha256(fc.encode()).hexdigest()}
                SEED_DIR.mkdir(exist_ok=True)
                path=SEED_DIR/(cutoff+'.json.gz'); temp=path.with_suffix('.tmp')
                with gzip.open(temp,'wt',encoding='utf-8',compresslevel=6) as f: json.dump(seed,f,separators=(',',':'))
                temp.replace(path)
                ready=get_prepared_assessment(tx,cutoff,saved_only=True,**args)
                assert ready['cache']=='precomputed'
                print('PRECOMPUTED',cutoff,ready['seconds'],flush=True)
            del result,warm,r,m,a,q
        again=get_assessment(tx,summaries[0]['cutoff'],**args); assert again['cache']=='hit'
        print('A-B-A reuse',again['seconds'],flush=True)
        print('RESULTS',json.dumps(summaries,default=str),flush=True)
if __name__=='__main__':main()
