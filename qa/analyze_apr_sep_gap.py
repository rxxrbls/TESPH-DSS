"""Read the available gap evidence and print aggregate counts without identifiers."""
import json
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from etl import extract_file
from etl_config import CURRENT_INVENTORY_SOURCE
from qa.build_ta_stock_reconciliation_scenario import DAYS, END, ROOT, START, verified_inputs
from sales_processing import build_processed_sales_table


def main():
    tx, crosswalk, mapping, catalog_review, _ = verified_inputs()
    order_files = sorted((ROOT / "raw_data/2026").glob("*.xlsx"))
    workbook_dates = {}
    for file in order_files:
        lines = extract_file(file)
        dates = pd.to_datetime(lines["Order Creation Date"], format="mixed", errors="raise").dt.normalize()
        workbook_dates[file.name] = {
            "rows": len(lines), "first_order": str(dates.min().date()), "last_order": str(dates.max().date()),
            "gap_rows": int(dates.between(START, END).sum()),
        }
    refund = pd.read_csv(ROOT / "prepared_return_refund_backend.csv", dtype=str)
    refund_dates = {}
    for column in ("Order Creation Time", "Order Creation Date", "Return Creation Time", "Refund Completed Time",
                   "Return Delivery Completed Time"):
        if column in refund:
            dates = pd.to_datetime(refund[column], format="mixed", errors="coerce").dt.normalize()
            refund_dates[column] = {"dated_lines": int(dates.notna().sum()), "gap_rows": int(dates.between(START, END).sum()),
                                    "last_date": str(dates.max().date())}
    actual = build_processed_sales_table(tx)
    crosswalk_reason = crosswalk.review_reasons.fillna("").str.split(" | ", regex=False).explode()
    payload = {
        "gap_start": str(START.date()), "gap_end": str(END.date()), "days_inclusive": len(DAYS),
        "raw_workbooks_2026": workbook_dates,
        "last_prepared_order_date": str(pd.to_datetime(tx.order_date).max().date()),
        "last_qualifying_recorded_sale": str(pd.to_datetime(actual["Sales Date"]).max().date()),
        "prepared_gap_lines": int(pd.to_datetime(tx.order_date).dt.normalize().between(START, END).sum()),
        "inventory_sources": sorted(file.name for file in CURRENT_INVENTORY_SOURCE.parent.iterdir() if file.is_file()),
        "stock_rows": len(crosswalk), "stock_match_status": crosswalk.match_status.value_counts().to_dict(),
        "stock_rows_with_reused_sku": int(crosswalk.reused_sku.sum()),
        "stock_rows_invalid_stock": int(crosswalk.stock_valid.eq(False).sum()),
        "stock_reason_counts_nonexclusive": crosswalk_reason[crosswalk_reason.ne("")].value_counts().to_dict(),
        "catalog_review": catalog_review.Reason.value_counts().to_dict(),
        "accepted_match_methods": crosswalk.loc[crosswalk.product_key.isin(mapping.product_key),
                                                  "match_method"].value_counts().to_dict(),
        "accepted_total": len(mapping), "accepted_identity_basis": mapping["Identity Basis"].value_counts().to_dict(),
        "refund_evidence_dates": refund_dates,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
