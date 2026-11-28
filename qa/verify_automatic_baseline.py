"""Isolated genuine-data login-state regression, without a browser or real credentials."""
import sys, time, tempfile, json, importlib.util, types, functools, sqlite3
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
shim = importlib.util.find_spec('streamlit') is None
if shim:
    st = types.ModuleType('streamlit'); st.session_state = {}
    st.cache_data = st.cache_resource = lambda **kw: (lambda f: f)
    sys.modules['streamlit'] = st
else:
    import streamlit as st
from utils import state, loading_cache, inventory_store, recommendation_store
from runtime_data_store import load_active_state
from return_refund_store import load_upload_summary
from utils.assessment_dates import current_decision_rows

def main():
    start=time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        root=Path(tmp); sales=root/'sales.db'; stock=root/'account.db'; refunds=root/'refund.db'
        stack.enter_context(patch('mca_refresh.review_path',return_value=refunds))
        for module, names in [(inventory_store,('initialize_bundled_stock','load_active_inventory_metadata','load_active_inventory_snapshot','update_active_inventory_downstream_status')), (recommendation_store,('save_bundle','load_bundle'))]:
            for name in names:
                stack.enter_context(patch.object(module,name,functools.partial(getattr(module,name),db_path=stock)))
        rt=load_active_state(db_path=sales); load_seconds=time.perf_counter()-start
        stack.enter_context(patch.object(loading_cache,'load_runtime_for_ui',return_value=rt))
        st.session_state.clear(); state.initialize_app_state(); st.session_state.update(authenticated=True,authenticated_username='isolated-test-owner')
        print('genuine sales loaded',len(rt.transactions),round(load_seconds,2),flush=True)
        t=time.perf_counter(); state.initialize_authenticated_results(); elapsed=time.perf_counter()-t
        assert not st.session_state.get('_runtime_restore_error'), st.session_state.get('_runtime_restore_error')
        assert not st.session_state.get('_baseline_stock_error'), st.session_state.get('_baseline_stock_error')
        meta=state.get_inventory_snapshot_metadata(); assert meta and meta['inventory_rows']==1980 and meta['stock_definition_status']=='pending_client_confirmation', meta
        assert state.get_inventory_validation()['stock_definition_status']=='pending_client_confirmation'
        assert state.has_valid_analytics_for_active_dataset()
        assert state.has_valid_forecast_for_active_dataset(),st.session_state.get('forecast_error_message')
        assert state.has_valid_prescriptive_for_active_dataset(),st.session_state.get('prescriptive_error_message')
        f=state.get_forecast_results()['forecast_output']; assert len(f)==3360 and f.Forecast.eq(0).all()
        r=state.get_risk_results(); m=state.get_mca_results(); rec=state.get_recommendation_results()
        assert (len(r),len(rec),len(m))==(480,480,462)
        for frame in (r,m,rec):
            assert frame['Stock Sellability Status'].eq('Unconfirmed — historical evidence only').all()
            assert not frame['Operational Date Candidate'].any()
            assert current_decision_rows(frame,today='2026-09-09').empty
        summary=load_upload_summary(refunds); assert (summary['requests'],summary['counted_units'],summary['unresolved_lines'],summary['status'])==(2839,7451,48,'Needs Review'),summary
        print('all connected results',len(f),len(r),len(rec),len(m),'seconds',round(elapsed,2),flush=True)
        with patch.object(loading_cache,'load_stock_forecast_for_ui',side_effect=AssertionError('forecast recalculated')) as fc, patch('mca_refresh.refresh_connected',side_effect=AssertionError('prescriptive recalculated')) as pc:
            t=time.perf_counter(); state.initialize_authenticated_results(); state.ensure_derived_outputs_for_active_dataset(include_prescriptive=True); rerun=time.perf_counter()-t
            assert not fc.called and not pc.called
            st.session_state.clear(); state.initialize_app_state(); st.session_state.update(authenticated=True,authenticated_username='isolated-test-owner')
            t=time.perf_counter(); state.initialize_authenticated_results(); second=time.perf_counter()-t
            assert state.has_valid_prescriptive_for_active_dataset(),st.session_state.get('prescriptive_error_message')
            assert state.get_inventory_snapshot_metadata()['snapshot_id']==meta['snapshot_id']
            assert not fc.called and not pc.called
        with sqlite3.connect(stock) as conn: assert conn.execute('SELECT count(*) FROM inventory_snapshots').fetchone()[0]==1
        print(json.dumps(dict(streamlit_shim=shim,sales_rows=len(rt.transactions),stock_rows=meta['inventory_rows'],refund_requests=summary['requests'],counted_units=summary['counted_units'],unresolved_lines=summary['unresolved_lines'],refund_status=summary['status'],forecast_rows=len(f),risk_rows=len(r),recommendation_rows=len(rec),mca_rows=len(m),stock_sellability=meta['stock_definition_status'],sales_load_seconds=load_seconds,connected_initialization_seconds=elapsed,rerun_seconds=rerun,new_session_seconds=second,forecast_and_prescription_reused=True),indent=2),flush=True)
if __name__=='__main__': main()
