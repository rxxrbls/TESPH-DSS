"""Backend and controller regression tests; no real Streamlit browser claims."""
from contextlib import nullcontext
from datetime import date
from hashlib import sha256
import gzip
import json
from types import SimpleNamespace

import pandas as pd
import pytest
from test_historical_assessment import fixture
from utils import historical_assessment_seed as seed
from utils.historical_assessment import calculate_assessment
from utils.historical_forecast_cache import _encode_results
from utils.recommendation_store import _encode_frame
from utils.product_reference import product_reference
from utils.release_presentation import public_export
from utils.filter_backend import search_rows

CUTOFF = date(2026,6,30)


def make_seed(directory, tx, fc, stock, meta):
    fc = dict(fc, _historical_exploration=True, _historical_cutoff=CUTOFF.isoformat(), _retrospective_categories=['A','B'])
    result = calculate_assessment(tx,fc,CUTOFF,stock,meta,None)
    payload = json.dumps({'context':result['context'],'tables':{n:_encode_frame(f.reset_index(drop=True)) for n,f in result['tables'].items()}},separators=(',',':'))
    display = _encode_results(fc)
    inputs = dict(dataset_id='fixture',revision='one',categories=('A','B'),crosswalk=stock,metadata=meta,evidence=None)
    file = directory/(CUTOFF.isoformat()+'.json.gz')
    data = dict(input_signature=seed.input_signature(cutoff=CUTOFF,**inputs),payload=payload,payload_sha256=sha256(payload.encode()).hexdigest(),historical_forecast_display_payload=display,forecast_payload_sha256=sha256(display.encode()).hexdigest())
    with gzip.open(file,'wt',encoding='utf-8') as f: json.dump(data,f)
    return inputs,result,file,data


def test_saved_only_never_falls_back_and_forecast_reuses_evidence(tmp_path,monkeypatch):
    tx,fc,stock,meta=fixture(); inputs,expected,file,data=make_seed(tmp_path,tx,fc,stock,meta)
    def forbidden(*a,**k): pytest.fail('Saved assessment started a computation')
    monkeypatch.setattr(seed,'get_assessment',forbidden)
    assert seed.compatible_periods(seed_dir=tmp_path,**inputs)==(CUTOFF,)
    actual=seed.get_prepared_assessment(tx,CUTOFF,owner='owner',seed_dir=tmp_path,saved_only=True,**inputs)
    assert actual['cache']=='precomputed' and actual['context']==expected['context']
    forecasts=seed.get_precomputed_forecast(CUTOFF,owner='owner',seed_dir=tmp_path,**inputs)
    pd.testing.assert_frame_equal(forecasts['results']['forecast_output'],fc['forecast_output'],check_dtype=False,check_exact=True)
    assert seed.get_precomputed_forecast(CUTOFF,owner='',seed_dir=tmp_path,**inputs) is None
    for overrides in ({'revision':'new'}, {'categories':('A',)}, {'metadata':dict(meta,stock_definition_status='confirmed_net_sellable')}):
        changed=inputs|overrides
        assert not seed.compatible_periods(seed_dir=tmp_path,**changed)
        with pytest.raises(seed.SavedPeriodUnavailable): seed.get_prepared_assessment(tx,CUTOFF,owner='owner',saved_only=True,seed_dir=tmp_path,**changed)
    # Corruption after discovery must never enter the forecasting fallback.
    with gzip.open(file,'wt',encoding='utf-8') as f: json.dump(data|{'payload_sha256':'bad'},f)
    with pytest.raises(seed.SavedPeriodUnavailable): seed.get_prepared_assessment(tx,CUTOFF,owner='owner',saved_only=True,seed_dir=tmp_path,**inputs)
    assert seed.get_precomputed_forecast(CUTOFF,owner='owner',seed_dir=tmp_path,**inputs) is None


def test_shared_controller_reuses_one_result_and_failed_custom_requires_apply(tmp_path,monkeypatch):
    from utils import historical_assessment_ui as ui
    tx,fc,stock,meta=fixture(); inputs,expected,_,_=make_seed(tmp_path,tx,fc,stock,meta)
    selection=[ui.LATEST,CUTOFF,meta['stock_as_of']]; state={'authenticated_username':'owner','active_dataset_id':'fixture'}; calls=[]; errors=[]
    class Stop(BaseException): pass
    def stop(): raise Stop()
    fake=SimpleNamespace(session_state=state,caption=lambda *_:None,info=lambda *_:None,warning=lambda *a:errors.append(a),error=lambda *a:errors.append(a),html=lambda *_:None,spinner=lambda *_:nullcontext(),stop=stop,rerun=lambda **_:pytest.fail('Unexpected rerun'))
    monkeypatch.setattr(ui,'st',fake)
    monkeypatch.setattr(ui.state,'get_prepared_transactions',lambda:tx)
    monkeypatch.setattr(ui.state,'forecast_authority_changed',lambda:False)
    monkeypatch.setattr(ui,'approved_categories',lambda _:['A','B'])
    monkeypatch.setattr(ui,'_bounds',lambda *_:(CUTOFF,CUTOFF))
    monkeypatch.setattr(ui,'forecast_data_revision',lambda _:'one')
    monkeypatch.setattr(ui,'runtime_seed_inputs',lambda *a,**k:dict(inputs))
    monkeypatch.setattr(ui,'dependency_version',lambda:'dependency')
    monkeypatch.setattr(ui,'snapshot_options',lambda *a:({meta['stock_as_of']:meta['snapshot_id']},meta['stock_as_of']))
    monkeypatch.setattr(ui,'compatible_periods',lambda **kw:seed.compatible_periods(seed_dir=tmp_path,**kw))
    def panel(page,fields,**kwargs):
        assert page=='ha' and ui.CUSTOM in fields[0][3] and ui.SAVED_PREFIX+CUTOFF.isoformat() in fields[0][3]
        return list(selection)
    monkeypatch.setattr(ui,'filter_panel',panel)
    def load(*a,**k):
        calls.append(k['saved_only'])
        if not k['saved_only']: raise ValueError('deliberate custom failure')
        return seed.get_prepared_assessment(*a,seed_dir=tmp_path,**k)
    monkeypatch.setattr(ui,'get_prepared_assessment',load)
    assert ui.render_assessment_controls(fc) is None and not calls
    selection[0]=ui.SAVED_PREFIX+CUTOFF.isoformat()
    first=ui.render_assessment_controls(fc)
    assert calls==[True]
    assert ui.render_assessment_controls(fc) is first and ui.render_assessment_controls(fc) is first
    assert calls==[True]
    selection[0]=ui.CUSTOM
    for _ in range(2):
        with pytest.raises(Stop): ui.render_assessment_controls(fc)
    assert calls==[True,False] and '_ha_active_result' not in state
    state['_ha_apply_sequence']=1
    with pytest.raises(Stop): ui.render_assessment_controls(fc)
    assert calls==[True,False,False]
    selection[0]=ui.LATEST
    assert ui.render_assessment_controls(fc) is None and '_ha_failed_attempt' not in state


def test_reference_search_and_unverified_export():
    ref=product_reference('variation-a')
    frame=pd.DataFrame({'SKU':['001 02','INTERNAL::hidden'],'Product':['A','B'],'Product Reference':[ref,product_reference('variation-b')],'mapping_review_required':[True,False]})
    assert search_rows(frame,ref)['Product'].tolist()==['A']
    assert search_rows(frame,'001 02').empty
    export=public_export(frame)
    assert export['Item Code'].tolist()==['Item code not verified','Item code unavailable']
    assert export['Product Reference'].tolist()==frame['Product Reference'].tolist()
