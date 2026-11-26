"""Focused audit regressions, independent of missing historical CSV payloads."""
import hashlib
import json
from datetime import date

import pytest

from baseline_integrity import BaselineUnavailableError, STOCK, verify_payload
from etl_inventory import load_current_inventory, validate_current_inventory
from etl_config import InventoryConfig


def test_payload_requires_exact_size_and_digest(tmp_path):
    data = b'actual,content\n1,2\n'
    path = tmp_path / 'baseline.csv'
    path.write_bytes(data)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'included': [{'path': path.name, 'payload_size': len(data), 'payload_sha256': hashlib.sha256(data).hexdigest()}]}))
    assert verify_payload(path.name, root=tmp_path, manifest=manifest) == path
    path.write_bytes(data.replace(b'1', b'9'))
    with pytest.raises(BaselineUnavailableError, match='SHA-256'):
        verify_payload(path.name, root=tmp_path, manifest=manifest)
    path.write_bytes(b'version https://git-lfs.github.com/spec/v1\n')
    with pytest.raises(BaselineUnavailableError, match='Git LFS pointer'):
        verify_payload(path.name, root=tmp_path, manifest=manifest)


def test_stock_source_is_genuine_but_sellability_is_not_automatic():
    config = InventoryConfig(source_path=verify_payload(STOCK), stock_as_of=date(2026, 9, 9))
    report = validate_current_inventory(load_current_inventory(config), config)
    assert report['valid'] and report['row_count'] == 1980
    assert report['stock_definition_status'] == 'pending_client_confirmation'


def test_baseline_refund_bootstrap_does_not_replace_saved_policy(tmp_path):
    import sqlite3
    from return_refund_store import refresh_batch
    path = tmp_path / 'review.db'
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE state(name TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        conn.execute('INSERT INTO state VALUES (?,?)', ('coverage', '{"existing":true}'))
    def forbidden(*args):
        pytest.fail('Existing evidence must not be replaced or recalculated')
    assert refresh_batch(path, batch_type='return_refund', calculate=forbidden, only_if_absent=True) is None
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT payload FROM state WHERE name=?', ('coverage',)).fetchone()[0] == '{"existing":true}'
