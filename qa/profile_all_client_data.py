"""Profile every supplied client row locally; emit aggregate statistics only."""
from pathlib import Path
import sys, json, hashlib
from zipfile import ZipFile
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl import standardize_text_value, load_final_table
from etl_config import InventoryConfig, MEASURE_COLUMNS, DATE_SOURCE_COLUMNS
from etl_inventory import load_current_inventory, build_inventory_crosswalk
from sales_processing import recognized_sales_status, build_processed_sales_table
from prescriptive_pipeline import build_sku_mapping_from_stock_upload
from active_inventory import resolve_product_identities
from three_criterion_mca import evaluate_requests, Coverage
from analytics_calculations import prepare_transactions

OUT = ROOT / ".artifacts/client_data_audit"
OUT.mkdir(parents=True, exist_ok=True)
CLIENT = ROOT.parents[3]
SAFE_VALUES = {"Order Status", "Return / Refund Status", "Return Type", "Return/Refund Solution"}
MEASURES = {"Quantity", "Returned quantity", "Return Quantity", "Stock", "Price", "Unit Price",
            "Total Buyer Payment", "Refund Total Amount", "Deal Price", "Service Fee"}
profiles, summaries, statuses = [], {}, {}

def profile(name, frame):
    summaries[name] = {"rows": len(frame), "columns": len(frame.columns),
                       "exact_duplicate_rows": int(frame.duplicated().sum())}
    for column in frame:
        values = frame[column]
        text = values.astype("string")
        null = values.isna()
        blank = text.str.strip().eq("").fillna(False)
        present = ~null & ~blank
        numeric = pd.to_numeric(text.where(present), errors="coerce")
        row = {"dataset": name, "field": column, "rows": len(frame),
               "null": int(null.sum()), "blank_nonnull": int(blank.sum()),
               "populated": int(present.sum()), "zero": int(numeric.eq(0).sum()),
               "distinct_populated": int(text[present].nunique())}
        measure_name = column.casefold()
        is_measure = column in MEASURES or any(word in measure_name for word in
            ("price", "quantity", "amount", "discount", "fee", "rebate", "weight", "payment", "escrow", "offset"))
        if is_measure:
            row.update(numeric_count=int(numeric.notna().sum()),
                       invalid_numeric=int((present & numeric.isna()).sum()),
                       negative=int(numeric.lt(0).sum()), total=float(numeric.sum()),
                       minimum=float(numeric.min()) if numeric.notna().any() else None,
                       maximum=float(numeric.max()) if numeric.notna().any() else None)
        # Only named transaction timestamp fields are parsed. Customer fields are counts only.
        if column in {"Order Creation Date", "Order Paid Time", "Order Complete Time", "order_date",
                      "Return Creation Time", "Refund Completed Time", "Return Delivery Completed Time"}:
            dates = pd.to_datetime(text.where(present), errors="coerce", format="mixed")
            row.update(valid_dates=int(dates.notna().sum()),
                       invalid_dates=int((present & dates.isna()).sum()),
                       date_min=str(dates.min()) if dates.notna().any() else None,
                       date_max=str(dates.max()) if dates.notna().any() else None)
        profiles.append(row)
        if column in SAFE_VALUES:
            statuses[name + " / " + column] = text.fillna("<null>").value_counts().to_dict()
    if {"Product Name", "Variation Name"}.issubset(frame):
        summaries[name]["distinct_product_variations"] = len(frame[["Product Name","Variation Name"]].drop_duplicates())
    for column in ["SKU Reference No.", "SKU", "product_key", "Product ID", "Variation ID", "Return ID", "Order ID"]:
        if column in frame:
            v=frame[column].astype("string").str.strip()
            summaries[name][column + " distinct_nonblank"] = int(v[v.notna() & v.ne("")].nunique())

def main():
    files=sorted(p for p in (ROOT/"raw_data").glob("*/*.xlsx") if p.parent.name.isdigit())
    hashes={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    parts=[]
    for i,p in enumerate(files):
        with pd.ExcelFile(p,engine="openpyxl") as book:
            sheet=next((s for s in book.sheet_names if s.casefold()=="orders"),book.sheet_names[0])
            frame=pd.read_excel(book,sheet_name=sheet,dtype=str,keep_default_na=False)
        frame["audit_source_file"]=p.name
        parts.append(frame)
        if (i+1)%12==0: print(f"Read {i+1}/{len(files)} complete order workbooks",flush=True)
    raw=pd.concat(parts,ignore_index=True)
    profile("orders_raw",raw.drop(columns="audit_source_file"))
    prepared=load_final_table("prepared_transactions")
    profile("orders_etl",prepared)
    cfg=InventoryConfig(stock_as_of=pd.Timestamp("2026-09-09"),stock_definition_confirmed=True)
    hashes[str(cfg.source_path)]=hashlib.sha256(cfg.source_path.read_bytes()).hexdigest()
    stock=load_current_inventory(cfg)
    profile("stock_raw",stock)
    handoff=CLIENT/"RETURN_REFUND_HANDOFF-20261016T123959Z-1-001.zip"
    hashes[str(handoff)]=hashlib.sha256(handoff.read_bytes()).hexdigest()
    with ZipFile(handoff) as z:
        lines=pd.read_csv(z.open("RETURN_REFUND_HANDOFF/prepared_return_refund.csv"),dtype=str,keep_default_na=False)
        requests=pd.read_csv(z.open("RETURN_REFUND_HANDOFF/return_refund_requests.csv"),dtype=str,keep_default_na=False)
    profile("refund_source_preserving_handoff",lines)
    profile("refund_request_handoff",requests)
    refund=pd.read_csv(ROOT/"prepared_return_refund_backend.csv",dtype=str,keep_default_na=False)
    profile("refund_backend",refund)
    empty_path=CLIENT/"Order.return_refund.20200501_20200531.xls"
    hashes[str(empty_path)]=hashlib.sha256(empty_path.read_bytes()).hexdigest()
    with empty_path.open("rb") as handle:
        empty=pd.read_excel(handle,engine="openpyxl",dtype=str,keep_default_na=False)
    profile("refund_original_may2020",empty)

    # Compare all retained order lines by source identity and business payload.
    columns=["Order ID","Product Name","Variation Name","Order Status","SKU Reference No.","Quantity",
             "Returned quantity","Total Buyer Payment","Order Creation Date"]
    def payload(frame):
        normalized=frame[columns].copy()
        for col in columns:
            normalized[col]=normalized[col].map(standardize_text_value).astype("string").fillna("")
        for col in ["Quantity","Returned quantity","Total Buyer Payment"]:
            normalized[col]=pd.to_numeric(normalized[col],errors="coerce").fillna(0).astype(float)
        normalized["Order Creation Date"]=pd.to_datetime(normalized["Order Creation Date"],errors="coerce",format="mixed")
        return pd.util.hash_pandas_object(normalized,index=False).value_counts()
    r,p=payload(raw),payload(prepared)
    delta=r.subtract(p,fill_value=0)
    summaries["order_reconciliation"]={"source_files":len(files),"raw_rows":len(raw),"etl_rows":len(prepared),
     "raw_payloads_absent_from_etl":int(delta.clip(lower=0).sum()),
     "etl_payloads_absent_from_raw":int((-delta).clip(lower=0).sum())}

    # Each common field is compared across all deduplicated source identities.
    raw_unique = raw.drop_duplicates(subset=[c for c in raw if c != "audit_source_file"])
    identity = ["Order ID", "Product Name", "Variation Name"]
    raw_base = raw_unique[identity].copy()
    etl_base = prepared[identity].copy()
    for table in (raw_base, etl_base):
        for column in identity:
            table[column] = table[column].map(standardize_text_value).astype("string").fillna("")
    comparisons = []
    for column in [c for c in raw_unique if c in prepared]:
        def canonical(values):
            if column in MEASURE_COLUMNS:
                return pd.to_numeric(values, errors="coerce").astype(float).astype("string").fillna("<missing>")
            if column in DATE_SOURCE_COLUMNS:
                return pd.to_datetime(values, errors="coerce", format="mixed").astype("string").fillna("<missing>")
            return values.map(standardize_text_value).astype("string").fillna("")
        left = raw_base.assign(audit_value=canonical(raw_unique[column]))
        right = etl_base.assign(audit_value=canonical(prepared[column]))
        difference = pd.util.hash_pandas_object(left,index=False).value_counts().subtract(
            pd.util.hash_pandas_object(right,index=False).value_counts(),fill_value=0)
        comparisons.append({"field":column,"source_values_unmatched":int(difference.clip(lower=0).sum()),
                            "etl_values_unmatched":int((-difference).clip(lower=0).sum())})
    pd.DataFrame(comparisons).to_csv(OUT/"source_etl_field_comparison.csv",index=False)

    cross=build_inventory_crosswalk(stock,load_final_table("dim_product"),cfg)
    mapping,review=build_sku_mapping_from_stock_upload(prepared,cross,stock_as_of=cfg.stock_as_of,as_of=cfg.stock_as_of)
    summaries["mapping"]={"crosswalk_status":cross.match_status.value_counts().to_dict(),
                         "admission_reasons":review.Reason.value_counts().to_dict(),
                         "mapped_products":int(mapping.active.sum()),
                         "internal_identities":int(mapping.SKU.astype("string").str.startswith("INTERNAL::",na=False).sum())}
    sales=build_processed_sales_table(prepared)
    profile("processed_sales",sales)
    summaries["sales_status_rules"]={}
    for status,group in prepared.groupby("Order Status",dropna=False):
        quantity=pd.to_numeric(group.Quantity,errors="coerce")
        summaries["sales_status_rules"][str(status)]={"rows":len(group),"units":float(quantity.sum()),
            "recognized_sales_status":bool(recognized_sales_status(pd.Series([status])).iloc[0])}
    # Whole refund snapshot joins to exact order/product/variation keys.
    coverage=Coverage("2020-05-22","2026-04-24","2020-05-01","2026-04-24","2026-10-15","2026-10-16",established=True)
    rates,decisions=evaluate_requests(prepared,refund,mapping.loc[mapping.active,["product_key","SKU"]],coverage)
    summaries["refund_review"]={"decisions":decisions["Review Decision"].value_counts().to_dict(),
                              "reasons":decisions["Review Reason"].value_counts().to_dict()}
    summaries["refund_backend_vs_handoff"]={"rows":len(refund),"source_lines":len(lines),
        "same_return_product_pairs":set(map(tuple,refund[["Return ID","product_key"]].values))==set(map(tuple,lines[["Return ID","product_key"]].values))}
    shared = sorted(set(lines.columns) & set(refund.columns))
    left = lines.sort_values(["Return ID", "product_key"]).reset_index(drop=True)
    right = refund.sort_values(["Return ID", "product_key"]).reset_index(drop=True)
    pd.DataFrame([{"field": col, "changed_rows": int(
        left[col].astype("string").fillna("").ne(right[col].astype("string").fillna("")).sum())}
        for col in shared]).to_csv(OUT/"refund_field_comparison.csv", index=False)
    summaries["source_preservation"]={"files_hashed":len(hashes),
     "all_unchanged":all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in hashes.items())}
    summaries["scope"]={"refund_original_monthly_workbooks":"72 monthly workbooks described by handoff; only empty May 2020 workbook available individually",
     "refund_profile":"All 3705 source-preserving handoff rows and every field inspected locally",
     "null_definition":"Missing cells or absent columns; blank_nonnull counts empty/whitespace strings; literal NA strings preserved",
     "privacy":"Distinct counts only for identifying fields; actual distinct values exported only for statuses and return solution/type"}
    pd.DataFrame(profiles).to_csv(OUT/"field_profile.csv",index=False)
    (OUT/"status_counts.json").write_text(json.dumps(statuses,indent=2,default=str),encoding="utf8")
    (OUT/"summary.json").write_text(json.dumps(summaries,indent=2,default=str),encoding="utf8")
    print(json.dumps({k:summaries[k] for k in ["order_reconciliation","mapping","refund_review","source_preservation"]},indent=2),flush=True)


if __name__ == "__main__":
    main()
