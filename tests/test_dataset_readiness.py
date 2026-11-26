"""Status-only regression: historical readiness is not purchasing permission."""
import ast
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pytest
from utils.dataset_readiness import dataset_status, refund_dataset_status, stock_dataset_ready
from utils import inventory_store
from utils.assessment_dates import assessment_context, current_decision_rows
from return_refund_store import load_upload_summary

@pytest.mark.parametrize('metadata,expected', [
    ({'validation_status':'validated','is_active':True,'stock_definition_status':'pending_client_confirmation','downstream_status':'pending'}, True),
    ({'validation_status':'validated','is_active':True,'stock_definition_status':'confirmed_net_sellable'}, True),
    ({'validation_status':'validated','is_active':False}, False),
    ({'validation_status':'failed','is_active':True}, False),
    (None, False),
])
def test_stock_status_is_structural_not_operational(metadata, expected):
    assert stock_dataset_ready(metadata) is expected
    assert dataset_status(expected, True) == ('Ready' if expected else 'Needs Review')
    assert dataset_status(expected) == ('Ready' if expected else 'Not Uploaded')

def test_genuine_baseline_statuses_in_isolated_runtime(tmp_path):
    from runtime_data_store import load_active_state
    from mca_refresh import bundled_refund_inputs, save_return_evidence
    rt = load_active_state(db_path=tmp_path/'sales.db')
    assert rt.bootstrapped_from_baseline and len(rt.transactions)==226203
    db = tmp_path/'account.db'
    md = inventory_store.initialize_bundled_stock('status-test-owner',rt.dataset_id,using_bundled_baseline=True,db_path=db)
    assert md['inventory_rows']==1980 and md['stock_as_of']=='2026-09-09'
    assert md['stock_definition_status']=='pending_client_confirmation'
    refund_db=tmp_path/'refund.db'
    with patch('mca_refresh.review_path',return_value=refund_db):
        inputs=bundled_refund_inputs(using_bundled_baseline=True)
        assert inputs
        save_return_evidence(rt.transactions,**inputs,only_if_absent=True)
    summary=load_upload_summary(refund_db)
    assert (summary['requests'],summary['counted_units'],summary['unresolved_lines'])==(2839,7451,48)
    assert (dataset_status(not rt.transactions.empty),dataset_status(stock_dataset_ready(md)),refund_dataset_status(summary))==('Ready','Ready','Needs Review')
    aligned=assessment_context('2026-09-09','2026-09-10','2026-09-16',today='2026-09-09')
    assert aligned['Operational Date Candidate']
    assert current_decision_rows(pd.DataFrame([{**aligned,'Stock Sellability Status':'Unconfirmed — historical evidence only'}]),today='2026-09-09').empty
    assert inventory_store.load_active_inventory_metadata('status-test-owner',rt.dataset_id,db_path=db)['stock_definition_status']=='pending_client_confirmation'
    assert inventory_store.initialize_bundled_stock('status-test-owner',rt.dataset_id,using_bundled_baseline=True,db_path=db)['snapshot_id']==md['snapshot_id']
    with patch('mca_refresh.review_path',return_value=refund_db):
        assert not bundled_refund_inputs(using_bundled_baseline=True)

def test_status_badges_render_existing_design_and_respect_refund_review():
    src=Path('pages/data_upload.py').read_text(encoding='utf-8')
    renderer=next(n for n in ast.walk(ast.parse(src)) if isinstance(n,ast.FunctionDef) and n.name=='_render_dataset_status')
    ns={}; exec(compile(ast.Module(body=[renderer],type_ignores=[]),'<status renderer>','exec'),ns)
    render=ns['_render_dataset_status']
    assert render('Ready')=='<b class="dataset-status-ready">✓ Ready</b>'
    assert render('Needs Review')=='<b class="dataset-status-needs-review">Needs Review</b>'
    assert render('Not Uploaded')=='<b class="dataset-status-not-uploaded">Not Uploaded</b>'
    assert 'Loaded · Needs Review' not in src
    assert 'Current Stock Inventory</span>' in src
    assert '_stock_status = dataset_status(_stock_ready, _stock_needs_review)' in src
    assert '_return_status = refund_dataset_status(_return_summary' in src
    assert refund_dataset_status({'status':'Needs Review'},True)=='Needs Review'
    assert refund_dataset_status({'status':'Ready'})=='Ready'
    assert refund_dataset_status(None,True)=='Needs Review'
    assert refund_dataset_status(None)=='Not Uploaded'
    app=Path('app.py').read_text(encoding='utf-8')
    assert 'September 9, 2026 snapshot' in app and 'Actual sellability remains subject to client confirmation' in app
    assert 'historical results are not current purchasing advice' in app

def test_priority_empty_state_keeps_refund_review_even_with_valid_rates():
    from contextlib import nullcontext
    import html
    class UI:
        def __init__(self): self.markup=[]
        def markdown(self,text,**kwargs): self.markup.append(text)
        def container(self,**kwargs): return nullcontext()
        def columns(self,*args,**kwargs): return [nullcontext(),nullcontext()]
    ui=UI()
    source=Path('pages/product_prioritization.py').read_text(encoding='utf-8')
    func=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name=='_render_empty_state_diagnostics')
    ns={'st':ui,'html':html}; exec(compile(ast.Module(body=[func],type_ignores=[]),'<priority status>','exec'),ns)
    ns[func.name](has_txns=True,txns_count=1,has_stock=True,stock_count=1,has_forecast=True,forecast_count=1,has_returns=True,refund_status='Needs Review',error_message=None)
    refund_card=next(m for m in ui.markup if '4. Return/Refund Evidence' in m)
    assert 'Needs Review</span>' in refund_card and 'Evidence is loaded' in refund_card
    assert 'Ready</span>' not in refund_card and 'Upload the actual cleaned' not in refund_card
