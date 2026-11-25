import json
import sqlite3
import ast
from pathlib import Path
from io import BytesIO
from return_refund_store import load_upload_summary


def database(tmp_path, snapshot, review, state='complete'):
    path=tmp_path/'review.db'
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE state(name TEXT PRIMARY KEY,payload TEXT)')
        for name,value in {'coverage':{'established':True},'snapshot':snapshot,'review':review,'review_state':state}.items():
            c.execute('INSERT INTO state VALUES (?,?)',(name,json.dumps(value)))
    return path


def test_summary_counts_all_requests_and_reviewed_lines_without_mca(tmp_path):
    path=database(tmp_path,[{'Return ID':'a'},{'Return ID':'a'},{'Return ID':'b'}],
        [{'Review Decision':'Counted','Recorded Units':2}, {'Review Decision':'Counted','Recorded Units':3},
         {'Review Decision':'Excluded','Recorded Units':8}])
    assert load_upload_summary(path)['requests']==2
    assert load_upload_summary(path)['counted_units']==5
    assert load_upload_summary(path)['status']=='Ready'


def test_missing_review_is_not_ready_or_zero(tmp_path):
    result=load_upload_summary(database(tmp_path,[{'Return ID':'a'}],[]))
    assert result['status']=='Needs Review' and result['counted_units'] is None


def test_pending_review_does_not_show_stale_units(tmp_path):
    result=load_upload_summary(database(tmp_path,[{'Return ID':'a'}],
        [{'Review Decision':'Counted','Recorded Units':2}],state='pending sales refresh'))
    assert result['status']=='Needs Review' and result['counted_units'] is None


def test_unresolved_review_remains_visible(tmp_path):
    result=load_upload_summary(database(tmp_path,[{'Return ID':'a'}],
        [{'Review Decision':'Unresolved','Recorded Units':2}]))
    assert result['status']=='Needs Review' and result['unresolved_lines']==1


def test_absent_and_verified_empty_evidence_are_distinct(tmp_path):
    assert load_upload_summary(tmp_path/'missing.db') is None
    result=load_upload_summary(database(tmp_path,[],[]))
    assert result['status']=='Ready' and result['counted_units']==0 and result['requests']==0


def test_same_filename_and_size_with_changed_content_is_new_upload():
    import hashlib
    tree=ast.parse(Path('pages/data_upload.py').read_text(encoding='utf-8'))
    functions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='_transaction_upload_signature']
    scope={'hashlib':hashlib}
    exec(compile(ast.Module(body=functions,type_ignores=[]),'upload-signature','exec'),scope)
    a,b=BytesIO(b'123'),BytesIO(b'456')
    for file in (a,b): file.name='sales.csv'; file.size=3
    signature=scope['_transaction_upload_signature']
    assert signature([a]) != signature([b])
    assert signature([a]) == signature([a])
