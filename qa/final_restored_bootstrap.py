import sys,time,json,tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from unittest.mock import patch
from runtime_data_store import load_active_state
from mca_refresh import bundled_refund_inputs,save_return_evidence
from return_refund_store import load_upload_summary,load_evidence
from baseline_integrity import STOCK,verify_payload
from etl_config import InventoryConfig
from etl_inventory import load_current_inventory,validate_current_inventory,build_inventory_crosswalk
from etl import load_final_table
from utils.inventory_store import save_active_inventory_snapshot,load_active_inventory_snapshot
from datetime import date
start=time.perf_counter()
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp); rt=load_active_state(db_path=root/'sales.db'); after=time.perf_counter(); tx=rt.transactions
 print('sales initialized',len(tx),rt.bootstrapped_from_baseline,round(after-start,2),flush=True)
 with patch('mca_refresh.review_path',return_value=root/'refund.db'):
  inputs=bundled_refund_inputs(using_bundled_baseline=rt.bootstrapped_from_baseline)
  assert inputs
  saved=save_return_evidence(tx,**inputs,only_if_absent=True)
  summary=load_upload_summary(root/'refund.db'); print('refund persisted',summary,flush=True)
  assert not bundled_refund_inputs(using_bundled_baseline=True)
  assert save_return_evidence(tx,**inputs,only_if_absent=True) is None
  assert load_evidence(root/'refund.db') is not None
  after_refund=time.perf_counter()
 cfg=InventoryConfig(source_path=verify_payload(STOCK),stock_as_of=date(2026,9,9),stock_definition_confirmed=True)
 inv=load_current_inventory(cfg); valid=validate_current_inventory(inv,cfg); cw=build_inventory_crosswalk(inv,load_final_table('dim_product'),cfg)
 kwargs=dict(owner_username='audit-only',dataset_id=rt.dataset_id,filename=Path(cfg.source_path).name,stock_as_of=date(2026,9,9),uploaded_at='audit',validated_at='audit',inventory=inv,crosswalk=cw,validation=valid,db_path=root/'account.db',only_if_absent=True)
 md=save_active_inventory_snapshot(**kwargs); assert md and save_active_inventory_snapshot(**kwargs) is None
 restored=load_active_inventory_snapshot('audit-only',rt.dataset_id,db_path=root/'account.db'); assert restored['metadata']['snapshot_id']==md['snapshot_id']
 assert len(restored['inventory'])==len(inv)
 out=dict(sales_rows=len(tx),distinct_orders=tx['Order ID'].nunique(),products=tx.product_key.nunique(),categories=tx.final_category.nunique(),sales_init_seconds=after-start,refund_init_seconds=after_refund-after,stock_init_seconds=time.perf_counter()-after_refund,refund_requests=summary['requests'],counted_units=summary['counted_units'],unresolved_lines=summary['unresolved_lines'],refund_status=summary['status'],stock_rows=len(inv),stock_confirmation='simulated for audit only; not client authorization',idempotent_refunds=True,idempotent_stock=True,stock_restore=True)
 print(json.dumps(out,indent=2),flush=True)
