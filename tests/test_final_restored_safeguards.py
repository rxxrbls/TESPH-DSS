"""Regression tests for restored-release persistence boundaries."""
from datetime import date
import json
import sqlite3
import pandas as pd
import pytest
import return_refund_store as store
from utils.inventory_store import save_active_inventory_snapshot


def test_evidence_reader_cannot_mix_concurrent_snapshot_and_coverage(tmp_path, monkeypatch):
    path = tmp_path / 'evidence.db'
    with sqlite3.connect(path) as conn:
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('CREATE TABLE state(name TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        conn.executemany('INSERT INTO state VALUES (?,?)', [(k, json.dumps(v)) for k,v in {'coverage':{'version':'old'},'snapshot':[{'item':'old'}],'snapshot_columns':['item']}.items()])
    original = store._read
    def concurrent_update(conn, key, fallback):
        result = original(conn, key, fallback)
        if key == 'coverage':
            with sqlite3.connect(path) as writer:
                writer.executemany('UPDATE state SET payload=? WHERE name=?', [(json.dumps(v),k) for k,v in {'coverage':{'version':'new'},'snapshot':[{'item':'new'}]}.items()])
        return result
    monkeypatch.setattr(store, '_read', concurrent_update)
    rows, policy = store.load_evidence(path)
    assert policy['version'] == rows.iloc[0]['item'] == 'old'


def test_explicitly_unconfirmed_inventory_cannot_be_activated(tmp_path):
    with pytest.raises(ValueError, match='sellable stock'):
        save_active_inventory_snapshot(owner_username='owner', dataset_id='data', filename='stock.xlsx', stock_as_of=date(2026,9,9), uploaded_at='now', validated_at='now', inventory=pd.DataFrame({'Stock':[2]}), crosswalk=pd.DataFrame({'SKU':['A']}), validation={'valid':True,'stock_definition_status':'pending_client_confirmation','row_checks':pd.DataFrame({'valid':[True]})}, db_path=tmp_path/'account.db')
    assert not (tmp_path/'account.db').exists()


def test_empty_refund_snapshot_requires_explicit_schema(tmp_path):
    from three_criterion_mca import REQUIRED
    path = tmp_path / 'empty.db'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE state(name TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        conn.executemany('INSERT INTO state VALUES (?,?)', [(k, json.dumps(v)) for k,v in {'coverage':{'established':True},'snapshot':[],'review':[],'review_state':'complete'}.items()])
    assert store.load_upload_summary(path)['counted_units'] is None
    assert store.load_evidence(path) is None
    with sqlite3.connect(path) as conn:
        conn.execute('INSERT INTO state VALUES (?,?)', ('snapshot_columns',json.dumps(list(REQUIRED))))
    assert store.load_upload_summary(path)['status'] == 'Ready'
    assert store.load_upload_summary(path)['counted_units'] == 0
    assert store.load_evidence(path)[0].empty
