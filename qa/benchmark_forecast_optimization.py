"""Reproducible isolated historical forecast benchmark; no live database writes.

Copy this script into the original project's qa directory to benchmark both
versions in the same installed environment. Compare the output digests only
under identical dependency versions and source snapshots.
"""
import argparse
from datetime import date, timedelta
from functools import partial
from hashlib import sha256
from pathlib import Path
import importlib.util
import inspect
import json
import statistics
import sys
import tempfile
import time
import types
from unittest.mock import patch
from contextlib import ExitStack

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
shim = importlib.util.find_spec('streamlit') is None
if shim:
    st = types.ModuleType('streamlit'); st.session_state = {}
    st.cache_data = lambda **kw: lambda f: f
    sys.modules['streamlit'] = st
else:
    import streamlit as st
import pandas as pd
from runtime_data_store import load_active_state
from utils import historical_forecast_cache as h
from utils.forecast_table import sku_forecast_table, forecast_period_units


def frame_digest(frame):
    digest = sha256(pd.util.hash_pandas_object(frame, index=True).values.tobytes())
    digest.update(repr(tuple(frame.columns)).encode())
    return digest.hexdigest()


def memory(entry):
    return int(sum(v.memory_usage(deep=True).sum() for v in entry['results'].values() if isinstance(v, pd.DataFrame)))


def peak_mib():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024**2 if sys.platform == 'darwin' else 1024)
    except ImportError:
        try:
            import psutil
            return getattr(psutil.Process().memory_info(), 'peak_wset', None) / 1024**2
        except (ImportError, TypeError):
            return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cutoff', type=date.fromisoformat, default=date(2022,8,3))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
        root = Path(td)
        for name in ('_load_db_cached', '_save_db_cached'):
            stack.enter_context(patch.object(h, name, partial(getattr(h,name), db_path=root/'historical.db')))
        # Thread-local owner/session is isolated even when Streamlit is installed.
        session = {'authenticated_username': 'benchmark-owner', 'inventory_snapshot_id': 'benchmark-stock'}
        stack.enter_context(patch.object(st, 'session_state', session))
        start = time.perf_counter(); tx = load_active_state(db_path=root/'sales.db').transactions
        load_time = time.perf_counter()-start
        kwargs = {'dataset_id':'benchmark-dataset', 'official_categories':frozenset({'Kitchenware','Toys','Electronics & Accessories'})}
        optimized = 'display_only' in inspect.signature(h.get_historical_cutoff_forecast).parameters
        revision_time = None
        if optimized:
            start=time.perf_counter(); kwargs['dataset_revision']=h.forecast_data_revision(tx); revision_time=time.perf_counter()-start
            kwargs['display_only']=True
        def fetch(): return h.get_historical_cutoff_forecast(tx,args.cutoff,**kwargs)
        start=time.perf_counter(); cold=fetch(); cold_time=time.perf_counter()-start
        assert cold['status']=='ready', cold['reason']
        start=time.perf_counter(); warm=fetch(); active_time=time.perf_counter()-start
        session.pop('_sf_active_forecast_view',None)
        if not optimized and hasattr(h._compute_cached_historical,'clear'): h._compute_cached_historical.clear()
        start=time.perf_counter(); disk=fetch(); disk_time=time.perf_counter()-start
        keys=('forecast_output','best_methods','validation_metrics','category_forecast','product_forecast')
        for key in keys:
            pd.testing.assert_frame_equal(cold['results'][key], disk['results'][key],check_dtype=False,check_exact=optimized,rtol=1e-12,atol=1e-12)
        table=sku_forecast_table(disk['results']); durations=[]
        for i in range(30):
            start=time.perf_counter(); selected=table.loc[table.Category.eq(table.Category.iloc[i%len(table)])]
            if i%2: selected=selected.iloc[:1]
            totals=forecast_period_units(disk['results'],selected,args.cutoff+timedelta(days=1),args.cutoff+timedelta(days=3))
            assert len(totals)==len(selected)
            durations.append(time.perf_counter()-start)
        print(json.dumps({'shim':shim,'python':sys.version.split()[0],'pandas':pd.__version__,
            'source_shape':tx.shape,'cutoff':str(args.cutoff),'load_seconds':load_time,'revision_seconds':revision_time,
            'cold_seconds':cold_time,'active_hit_seconds':active_time,'disk_hit_seconds':disk_time,
            'active_dataframe_bytes':memory(cold),'disk_dataframe_bytes':memory(disk),'peak_rss_mib':peak_mib(),
            'rows':len(cold['results']['forecast_output']),'units':float(cold['results']['forecast_output'].Forecast.sum()),
            'display_filter_median_seconds':statistics.median(durations),'display_filter_max_seconds':max(durations),
            'cold_frame_digests':{k:frame_digest(cold['results'][k]) for k in keys}},indent=2))

if __name__=='__main__': main()
