"""Check bundled periods in the installed runtime without computing any forecast.

Uses disposable SQLite stores, genuine baseline inputs, committed refund evidence,
and the actual cache readers. Run from the project root. Does not write seeds or
operational state. --benchmark measures backend reuse, not browser rendering.
"""
from pathlib import Path
import argparse, importlib.util, json, sys, tempfile, time, types
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
shim=importlib.util.find_spec('streamlit') is None
if shim:
    st=types.ModuleType('streamlit'); st.session_state={}; st.cache_data=st.cache_resource=lambda **kw:lambda f:f
    sys.modules['streamlit']=st
else:
    import streamlit as st
import numpy as np
import pandas as pd
from runtime_data_store import load_active_state
from utils.inventory_store import initialize_bundled_stock, load_active_inventory_snapshot
from mca_refresh import bundled_refund_inputs
from return_refund_store import refresh_batch, load_evidence
from category_scope import build_category_eligibility, selected_categories
from utils.forecast_execution import forecast_data_revision
from utils.historical_assessment_seed import compatible_periods, get_prepared_assessment, get_precomputed_forecast, input_signature, SavedPeriodUnavailable, SEED_DIR
from utils.product_reference import references, attach_references, identity_label, attach_stock_identifiers
from utils.release_presentation import public_export
from utils.filter_backend import search_rows
from utils.filter_identity import product_choices
from utils.stock_diagnostics import _memory
from utils.historical_assessment_ui import _active_result

EXPECTED=('2022-08-03','2025-12-31','2026-01-31','2026-02-28','2026-03-31','2026-04-24')

def forbidden(*a,**k):
    raise AssertionError('A saved period attempted a new calculation')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark',action='store_true')
    args=parser.parse_args()
    print('RUNTIME',json.dumps({'python':sys.version,'platform':sys.platform,'pandas':pd.__version__,'numpy':np.__version__,'streamlit':None if shim else st.__version__,'streamlit_shim':shim}),flush=True)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d); rt=load_active_state(db_path=p/'sales.db'); owner='saved-period-verification'; tx=rt.transactions
        meta=initialize_bundled_stock(owner,rt.dataset_id,using_bundled_baseline=True,db_path=p/'stock.db')
        bundle=load_active_inventory_snapshot(owner,rt.dataset_id,db_path=p/'stock.db')
        refunds=bundled_refund_inputs(using_bundled_baseline=True)
        refresh_batch(p/'refund.db',batch_type='return_refund',snapshot=refunds['snapshot'],coverage=refunds['coverage'],calculate=lambda *_:{'return_request_review':pd.DataFrame()})
        evidence=load_evidence(p/'refund.db'); cats=selected_categories(build_category_eligibility(tx)); rev=forecast_data_revision(tx)
        inputs=dict(dataset_id=rt.dataset_id,revision=rev,categories=cats,crosswalk=bundle['crosswalk'],metadata=bundle['metadata'],evidence=evidence)
        t=time.perf_counter(); dates=compatible_periods(**inputs); catalog=time.perf_counter()-t
        found=tuple(sorted(d.isoformat() for d in dates)); print('CATALOG',found,'seconds',catalog,'RSS',_memory(),flush=True)
        if found!=EXPECTED:
            print('INCOMPATIBLE', sorted(set(EXPECTED)-set(found)), 'No calculations performed. Use the documented isolated regeneration procedure.',flush=True)
            return 2
        results=[]
        refs=references(tx['product_key']); assert len(refs)==2116 and len(set(refs.values()))==2116
        for cutoff in EXPECTED:
            t=time.perf_counter(); result=get_prepared_assessment(tx,cutoff,owner=owner,saved_only=True,forecast_provider=forbidden,**inputs); elapsed=time.perf_counter()-t
            seed_forecast=get_precomputed_forecast(cutoff,owner=owner,**inputs)
            assert result['cache']=='precomputed' and seed_forecast and seed_forecast['status']=='ready'
            tables=result['tables']; forecast=seed_forecast['results']; mapping=tables['sku_mapping']; risk=tables['risk_results']; rec=tables['recommendation_results']; mca=tables['mca_results']
            # Exact forecast values for every eligible product, not only counts.
            by_sku=forecast['forecast_output'].groupby('SKU')['Forecast'].sum()
            actual=risk.set_index('SKU')['Forecast Demand']
            pd.testing.assert_series_equal(by_sku.sort_index(),actual.sort_index(),check_names=False,check_dtype=False,check_exact=True)
            expected_refs=mapping.set_index('SKU')['product_key'].map(refs)
            for name,table in tables.items():
                if name=='sku_mapping': continue
                assert table['Product Reference'].notna().all(),(cutoff,name)
                assert table['Product Reference'].eq(table['SKU'].map(expected_refs)).all(),(cutoff,name)
                assert table['SKU'].is_unique and not table['Operational Date Candidate'].any()
                # Existing UI search and CSV projection must retain the same reference.
                if not table.empty:
                    ref=table['Product Reference'].iloc[0]
                    match=search_rows(table,ref)
                    assert len(match)==1 and match.iloc[0]['Product Reference']==ref
                    exported=public_export(table)
                    assert exported['Product Reference'].equals(table['Product Reference'])
                    assert not any('product_key' in str(c).lower() for c in exported)
                    assert 'INTERNAL::' not in exported.to_csv(index=False)
                    choices=product_choices(table,'SKU','Product','SKU'); assert ref in choices[str(table.iloc[0]['SKU'])]
            sf_view=attach_references(forecast['forecast_output'],forecast['sku_mapping']); assert sf_view['Product Reference'].eq(sf_view['SKU'].map(expected_refs)).all()
            assert risk.loc[risk['Current Stock'].isna(),'Stock-Out Risk'].eq('Insufficient Stock Data').all()
            assert rec.loc[rec['Current Stock'].isna(),'Recommended Quantity'].isna().all()
            result_summary={'cutoff':cutoff,'seconds':elapsed,'forecast_rows':len(forecast['forecast_output']),'units':float(actual.sum()),'eligible':len(risk),'ranked':len(mca),'missing_stock':int(risk['Current Stock'].isna().sum()),'rss_mib':_memory()[0],'peak_mib':_memory()[1]}
            results.append(result_summary); print('SAVED',json.dumps(result_summary),flush=True)
            del result,tables,forecast,seed_forecast,risk,rec,mca,mapping,sf_view,exported,table,match,choices
        assert not compatible_periods(**(inputs|{'revision':'changed'}))
        altered=bundle['crosswalk'].copy(); altered.loc[altered.index[0],'Stock']=999
        assert not compatible_periods(**(inputs|{'crosswalk':altered}))
        modified=evidence[0].copy(); modified.loc[modified.index[0],'Return / Refund Status']='Changed status'
        assert not compatible_periods(**(inputs|{'evidence':(modified,evidence[1])}))
        try: get_prepared_assessment(tx,EXPECTED[0],owner=owner,saved_only=True,forecast_provider=forbidden,**(inputs|{'revision':'changed'}))
        except SavedPeriodUnavailable: pass
        else: raise AssertionError('Incompatible quick period did not stop')
        assert get_precomputed_forecast(EXPECTED[0],owner='',**inputs) is None
        print('INVALIDATION PASS: dataset, stock, refund content and authorization; saved-only mismatch never computes',flush=True)
        if args.benchmark:
            # Real seed retrieval + one active compact result; mock only the UI session.
            session={}; visits=[]; hits=[]
            with patch.object(st,'session_state',session):
                for cutoff in EXPECTED*5:
                    t=time.perf_counter()
                    sig=input_signature(cutoff=cutoff,**inputs)
                    key=(owner,rt.dataset_id,sig,meta['snapshot_id'],True)
                    def load():
                        result=get_prepared_assessment(tx,cutoff,owner=owner,saved_only=True,forecast_provider=forbidden,**inputs)
                        result['tables']={n:(attach_stock_identifiers(f,inputs['crosswalk'],result['tables']['sku_mapping']) if n!='sku_mapping' else f) for n,f in result['tables'].items()}
                        return result
                    view=_active_result(key,load); visits.append(time.perf_counter()-t)
                    for _ in range(2):
                        t=time.perf_counter(); other=_active_result(key,forbidden); hits.append(time.perf_counter()-t); assert other is view
                    assert len(session)==1
                    del view,other
                print('BENCHMARK',json.dumps({'period_selections':len(visits),'selection_median_s':float(np.median(visits)),'selection_max_s':max(visits),'active_view_reuses':len(hits),'reuse_max_s':max(hits),'rss_mib':_memory()[0],'peak_mib':_memory()[1]}),flush=True)
                session.clear()
        print('ALL SIX COMPATIBLE. No forecasting executed.',flush=True)
    return 0
if __name__=='__main__': raise SystemExit(main())
