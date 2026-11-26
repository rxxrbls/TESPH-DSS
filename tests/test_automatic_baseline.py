"""Targeted regression of the automatic historical baseline boundary."""
from datetime import date
import sqlite3
import pandas as pd
import pytest
from utils import inventory_store as store
from utils.assessment_dates import current_decision_rows, context_for_rows, assessment_context


def test_genuine_stock_autoload_and_no_overwrite(tmp_path, monkeypatch):
    db = tmp_path / 'account.db'
    assert store.initialize_bundled_stock('owner','replacement-sales',using_bundled_baseline=False,db_path=db) is None
    md = store.initialize_bundled_stock('owner','baseline',using_bundled_baseline=True,db_path=db)
    assert md['inventory_rows'] == 1980
    assert md['stock_as_of'] == '2026-09-09'
    assert md['stock_definition_status'] == 'pending_client_confirmation'
    snap = store.load_active_inventory_snapshot('owner','baseline',db_path=db)
    assert snap['validation']['valid'] and snap['validation']['stock_definition_status']=='pending_client_confirmation'
    assert snap['crosswalk']['stock_definition_status'].eq('pending_client_confirmation').all()
    assert store.initialize_bundled_stock('owner','baseline',using_bundled_baseline=True,db_path=db)['snapshot_id']==md['snapshot_id']
    args=dict(owner_username='owner',dataset_id='baseline',filename='updated.xlsx',stock_as_of=date(2026,11,26),uploaded_at='now',validated_at='now',inventory=snap['inventory'],crosswalk=snap['crosswalk'],validation=snap['validation'],db_path=db)
    with pytest.raises(ValueError,match='sellable stock'):
        store.save_active_inventory_snapshot(**args)
    args['validation'] = dict(snap['validation'],stock_definition_status='confirmed_net_sellable',stock_as_of=date(2026,11,26))
    args['crosswalk']=snap['crosswalk'].assign(stock_definition_status='confirmed_net_sellable',stock_as_of=date(2026,11,26))
    replacement=store.save_active_inventory_snapshot(**args)
    assert store.initialize_bundled_stock('owner','baseline',using_bundled_baseline=True,db_path=db)['snapshot_id']==replacement['snapshot_id']
    with sqlite3.connect(db) as conn:
        conn.execute('UPDATE inventory_snapshots SET is_active=0')
    monkeypatch.setattr('baseline_integrity.verify_payload',lambda *_: pytest.fail('removed snapshot must not be reread'))
    assert store.initialize_bundled_stock('owner','baseline',using_bundled_baseline=True,db_path=db) is None


def test_unconfirmed_evidence_blocks_even_date_aligned_operational_use():
    context=assessment_context('2026-11-25','2026-11-26','2026-12-02',today='2026-11-26')
    assert context['Operational Date Candidate']
    frame=pd.DataFrame([{**context,'Stock Sellability Status':'Unconfirmed — historical evidence only'}])
    assert current_decision_rows(frame,today='2026-11-26').empty
    assert not context_for_rows(context,frame,today='2026-11-26')['Operational Date Candidate']
