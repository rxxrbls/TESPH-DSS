"""Run genuine-data official baseline regression with per-frame hashes and RSS.

Run this file from either candidate with --root pointing to the source checkout.
Uses the isolated temporary SQLite stores in verify_automatic_baseline.py.
No client records or identifiers are written to benchmark output.
"""
import argparse, hashlib, importlib.util, json, os, sys, time
from pathlib import Path
from unittest.mock import patch


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    args=parser.parse_args(); root=args.root.resolve(); os.chdir(root); sys.path.insert(0,str(root))
    spec=importlib.util.spec_from_file_location('isolated_baseline',root/'qa'/'verify_automatic_baseline.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    import pandas as pd
    from utils import state
    fingerprints={}
    def collect(prefix, frames):
        for name,frame in frames.items():
            if isinstance(frame,pd.DataFrame):
                h=hashlib.sha256(pd.util.hash_pandas_object(frame,index=True).values.tobytes())
                h.update(repr((tuple(frame.columns),tuple(map(str,frame.dtypes)),tuple(frame.index.names))).encode())
                fingerprints[f'{prefix}.{name}']={'rows':len(frame),'sha256':h.hexdigest()}
    sf,sp=state.set_forecast_results,state.set_prescriptive_results
    def capture_forecast(results,*a,**kw):
        if isinstance(results,dict):collect('forecast',results)
        return sf(results,*a,**kw)
    def capture_prescription(risk,mca,recommendations,*a,**kw):
        collect('decision',{'risk':risk,'mca':mca,'recommendations':recommendations,'mca_audit':kw.get('mca_audit'),'mca_sensitivity':kw.get('mca_sensitivity')})
        return sp(risk,mca,recommendations,*a,**kw)
    start=time.perf_counter()
    with patch.object(state,'set_forecast_results',capture_forecast),patch.object(state,'set_prescriptive_results',capture_prescription):module.main()
    from utils.stock_diagnostics import _memory
    print('PHASE2_COMPARISON '+json.dumps({'shim':module.shim,'elapsed_seconds':time.perf_counter()-start,'rss_mib':_memory()[0],'peak_rss_mib':_memory()[1],'frames':fingerprints},sort_keys=True),flush=True)

if __name__=='__main__':main()
