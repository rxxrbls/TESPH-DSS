"""Read-only historical stock selection within the signed-in dataset scope."""
from contextlib import closing
from pathlib import Path
import sqlite3
from utils.inventory_store import _metadata, _frame_from_json
from utils.runtime_paths import OPERATIONAL_DB_PATH

DEMAND_ONLY='No stock comparison — demand only'

def snapshot_options(owner,dataset,active,*,db_path=OPERATIONAL_DB_PATH):
    # A deliberate removal (no active snapshot) must not reactivate older data.
    if not active or active.get('validation_status')!='validated':
        return {DEMAND_ONLY:None},DEMAND_ONLY
    sid=active.get('snapshot_id')
    label=f"{active['stock_as_of']} (active saved snapshot)"
    options={label:sid}
    path=Path(db_path)
    if path.is_file() and owner and dataset:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
            rows=conn.execute("SELECT snapshot_id,stock_as_of,validated_at FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? AND validation_status='validated' AND is_active=0 ORDER BY stock_as_of DESC,validated_at DESC",(owner,dataset)).fetchall()
        for stored,date,stamp in rows:
            options[f'{date} (saved comparison · {stored[-8:]})']=stored
    options[DEMAND_ONLY]=None
    return options,label

def load_archived_comparison(owner,dataset,snapshot_id,*,db_path=OPERATIONAL_DB_PATH):
    path=Path(db_path)
    if not all((owner,dataset,snapshot_id)) or not path.is_file(): return None
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        conn.row_factory=sqlite3.Row
        row=conn.execute("SELECT * FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? AND snapshot_id=? AND validation_status='validated' AND EXISTS (SELECT 1 FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? AND is_active=1 AND validation_status='validated')",(owner,dataset,snapshot_id,owner,dataset)).fetchone()
    return {'metadata':_metadata(row),'crosswalk':_frame_from_json(row['crosswalk_json'])} if row else None
