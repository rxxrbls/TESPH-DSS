"""Build a private, pseudonymized QA package from a fresh local SQLite publication."""
import hashlib
import hmac
import json
from collections import Counter
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analytics_calculations import prepare_transactions
from analytics_pipeline import run_analytics_pipeline
from etl import load_final_table, load_prepared_transactions
from etl_config import InventoryConfig
from etl_inventory import load_current_inventory, build_inventory_crosswalk
from forecasting_pipeline import run_forecasting_pipeline
from prescriptive_pipeline import build_sku_mapping_from_stock_upload, run_prescriptive_pipeline
from runtime_data_store import BASELINE_PATH, _empty_batches, load_active_processed_sales
from sales_processing import SALES_RULE_VERSION, sales_line_facts
from star_schema_db import LOAD_ORDER, load_runtime_snapshot
from three_criterion_mca import Coverage


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def protected_hashes():
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "raw_data", "final_outputs", "prepared_return_refund_backend.csv"],
        cwd=ROOT,
    ).decode().strip("\0").split("\0")
    return {name: sha(ROOT / name) for name in paths if name and (ROOT / name).is_file()}


def main():
    run_id = str(uuid4())
    out = ROOT / ".artifacts" / "supabase_qa" / run_id
    out.mkdir(parents=True)
    token_key = secrets.token_bytes(32)
    file_rows = {}

    def tokenize(values, domain):
        def token(value):
            if pd.isna(value) or not str(value).strip():
                return None
            return hmac.digest(token_key, f"{domain}:{str(value).strip()}".encode(), "sha256").hex()
        unique = {value: token(value) for value in values.dropna().unique()}
        return values.map(unique)

    def export(name, frame):
        frame = frame.assign(run_id=run_id)
        file_rows[name] = len(frame)
        frame.to_csv(out / (name + ".csv"), index=False)

    before = protected_hashes()
    lfs_paths = subprocess.check_output(["git", "lfs", "ls-files", "-l"], cwd=ROOT).decode().splitlines()
    checked_lfs = {}
    for entry in lfs_paths:
        oid, _, name = entry.split(" ", 2)
        if name in before:
            checked_lfs[name] = before[name] == oid
    assert checked_lfs.get("final_outputs/prepared_transactions.csv") and all(checked_lfs.values())
    tx = load_prepared_transactions()
    facts = sales_line_facts(tx)
    prepared = prepare_transactions(tx)
    np.testing.assert_array_equal(facts["Actual Sales Quantity"], prepared["Completed Quantity"])
    source = pd.DataFrame({
        "line_id": np.arange(1, len(tx) + 1),
        "order_token": tokenize(tx["Order ID"], "order"),
        "product_token": tokenize(tx["product_key"], "product"),
        "seller_sku_token": tokenize(tx["SKU Reference No."], "sku"),
        "order_status": tx["Order Status"],
        "order_date": pd.to_datetime(tx["order_date"]).dt.date,
        "quantity": tx["Quantity"],
        "order_returned_units": prepared["Demand Returned Quantity"],
        "historical_demand_units": prepared["Gross Demand"],
        "reported_decision": facts["Sales Decision"],
    })
    export("tesph_qa_source", source)
    raw_stats = {
        "source_rows": len(tx),
        "source_orders": int(source.order_token.nunique()),
        "source_order_products": int(source[["order_token", "product_token"]].drop_duplicates().shape[0]),
        "same_order_product_date_groups": int(source.groupby(
            ["order_token", "product_token", "order_date"], dropna=False).size().gt(1).sum()),
        "orders_with_multiple_statuses": int(source.groupby("order_token").order_status.nunique().gt(1).sum()),
        "order_products_with_multiple_statuses": int(
            source.groupby(["order_token", "product_token"]).order_status.nunique().gt(1).sum()
        ),
        "decisions": dict(Counter(facts["Sales Decision"])),
        "status_counts": {status: int(n) for status, n in tx["Order Status"].value_counts().items()},
    }
    print(json.dumps(raw_stats), flush=True)
    with TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp) / "audit.sqlite"
        load_runtime_snapshot(
            {name: load_final_table(name) for name in LOAD_ORDER}, tx, _empty_batches(),
            {"dataset_id": run_id, "baseline_path": str(BASELINE_PATH)}, path,
        )
        sql_sales = load_active_processed_sales(run_id, db_path=path)
        with closing(sqlite3.connect(path)) as conn:
            persisted = pd.read_sql_query(
                "SELECT source_rowid AS line_id, sold_quantity, sales_date "
                "FROM actual_sales_lines ORDER BY source_rowid", conn
            )
            table_columns = {name: [list(row) for row in conn.execute(f"PRAGMA table_info({name})")]
                             for name in ("actual_sales_lines", "processed_sales")}
        expected = facts[facts["Actual Sales Quantity"] > 0]
        assert persisted.line_id.tolist() == (expected.index + 1).tolist()
        np.testing.assert_array_equal(persisted.sold_quantity, expected["Actual Sales Quantity"])
        np.testing.assert_array_equal(pd.to_datetime(persisted.sales_date).dt.date, expected["Sales Date"])
        selected = source.iloc[persisted.line_id.to_numpy() - 1].reset_index(drop=True)
        for field in ("Order ID", "product_key", "SKU Reference No.", "Order Status"):
            pd.testing.assert_series_equal(
                sql_sales[field].astype("string"), tx.iloc[persisted.line_id.to_numpy() - 1][field].astype("string").reset_index(drop=True),
                check_names=False,
            )
        persisted = persisted.assign(**selected[["order_token", "product_token", "seller_sku_token", "order_status"]])
        export("tesph_qa_actual", persisted)
        raw_stats.update(sales_rows=len(sql_sales), sales_columns=len(sql_sales.columns),
                         qualifying_orders=int(selected.order_token.nunique()),
                         qualifying_order_products=int(selected[["order_token", "product_token"]].drop_duplicates().shape[0]),
                         sales_units=float(persisted.sold_quantity.sum()),
                         sales_missing_sku=int(persisted.seller_sku_token.isna().sum()),
                         historical_demand=float(source.historical_demand_units.sum()),
                         returned_units=float(source.order_returned_units.sum()))
    print("SQLite round-trip verified", json.dumps(raw_stats), flush=True)

    date = pd.Timestamp("2026-09-09")
    config = InventoryConfig(stock_as_of=date.date(), stock_definition_confirmed=True)
    stock = load_current_inventory(config)
    crosswalk = build_inventory_crosswalk(stock, load_final_table("dim_product"), config)
    mapped, _ = build_sku_mapping_from_stock_upload(tx, crosswalk, stock_as_of=date, as_of=date)
    active = mapped.loc[mapped.active]
    assert active.product_key.is_unique and active.SKU.is_unique
    export("tesph_qa_mapping", pd.DataFrame({
        "product_token": tokenize(active.product_key, "product"),
        "analysis_sku_token": tokenize(active.SKU, "sku"),
        "seller_sku_token": tokenize(active["Seller SKU"], "sku"),
        "identity_basis": active["Identity Basis"],
    }))
    stock_evidence = crosswalk.reset_index(drop=True)
    export("tesph_qa_stock", pd.DataFrame({
        "stock_line_id": stock_evidence.index + 1,
        "product_token": tokenize(stock_evidence.product_key, "product"),
        "seller_sku_token": tokenize(stock_evidence.SKU, "sku"),
        "stock_units": pd.to_numeric(stock_evidence.Stock, errors="coerce"),
        "snapshot_date": date.date(),
        "match_status": stock_evidence.match_status,
    }))
    forecast = run_forecasting_pipeline(tx, mapping=mapped)
    forecast["sku_mapping"] = mapped
    coverage = Coverage("2020-05-22", "2026-04-24", "2020-05-01", "2026-04-24",
                        "2026-10-15", "2026-10-16", established=True)
    refund_input = pd.read_csv(ROOT / "prepared_return_refund_backend.csv", dtype=str, keep_default_na=False)
    result = run_prescriptive_pipeline(
        tx, run_analytics_pipeline(tx), forecast, crosswalk, as_of=date,
        mca_return_snapshot=refund_input, mca_coverage=coverage,
    )
    forecast_lines = forecast["forecast_output"]
    eligibility = forecast["eligibility"]
    historical_daily = source.assign(order_date=pd.to_datetime(source.order_date)).groupby(
        ["product_token", "order_date"]
    ).historical_demand_units.sum()
    sku_to_product = dict(zip(active.SKU, tokenize(active.product_key, "product")))
    training = forecast["sku_dataset"]
    training_keys = pd.MultiIndex.from_arrays([training.SKU.map(sku_to_product), pd.to_datetime(training.Time)])
    np.testing.assert_allclose(training.Demand, historical_daily.reindex(training_keys).fillna(0))
    export("tesph_qa_forecast", pd.DataFrame({
        "analysis_sku_token": tokenize(forecast_lines.SKU, "sku"),
        "forecast_date": pd.to_datetime(forecast_lines.Time).dt.date,
        "forecast_units": forecast_lines.Forecast,
    }))
    export("tesph_qa_eligibility", pd.DataFrame({
        "product_token": tokenize(eligibility["Product Key"], "product"),
        "analysis_sku_token": tokenize(eligibility.SKU, "sku"),
        "eligibility_reason": eligibility.Reason, "eligible": eligibility.Eligible,
    }))
    risk = result["risk_results"].set_index("SKU")
    restock = result["recommendation_results"].set_index("SKU").reindex(risk.index)
    mca = result["mca_results"].set_index("SKU").reindex(risk.index)
    np.testing.assert_allclose(risk["Forecast Demand"], forecast_lines.groupby("SKU").Forecast.sum().reindex(risk.index))
    daily = risk["Forecast Demand"] / 7
    targets = np.ceil(daily * (risk["Supplier Lead Time"] + 7)) + np.ceil(daily)
    np.testing.assert_allclose(restock["Target Stock Level"], targets)
    np.testing.assert_allclose(restock["Recommended Quantity"], np.maximum(0, np.ceil(targets - risk["Current Stock"])))
    ranked = result["mca_results"]
    weights = [column for column in ranked if column.startswith("Weighted ")]
    assert len(weights) == 3
    np.testing.assert_allclose(ranked["SKU Priority Score"], ranked[weights].sum(axis=1))
    export("tesph_qa_decisions", pd.DataFrame({
        "analysis_sku_token": tokenize(pd.Series(risk.index), "sku"),
        "forecast_units": risk["Forecast Demand"].to_numpy(),
        "stock_units": risk["Current Stock"].to_numpy(),
        "lead_days": risk["Supplier Lead Time"].to_numpy(),
        "target_units": restock["Target Stock Level"].to_numpy(),
        "restock_units": restock["Recommended Quantity"].to_numpy(),
        "mca_score": mca["SKU Priority Score"].to_numpy(),
        "mca_rank": pd.array(mca["Priority Rank"], dtype="Int64"),
    }))
    review = result["return_request_review"].reset_index(drop=True)
    export("tesph_qa_refunds", pd.DataFrame({
        "refund_line_id": review.index + 1,
        "request_token": tokenize(review["Return ID"], "return"),
        "order_token": tokenize(review["Order ID"], "order"),
        "product_token": tokenize(review["product_key"], "product"),
        "refund_status": review["Return / Refund Status"],
        "recorded_units": review["Recorded Units"],
        "review_decision": review["Review Decision"],
        "review_reason": review["Review Reason"],
    }))
    raw_stats.update(
        stock_rows=len(stock), crosswalk_counts=dict(Counter(crosswalk.match_status)),
        accepted_mappings=len(active), mapped_internal=int(active.SKU.str.startswith("INTERNAL::").sum()),
        eligibility_counts=dict(Counter(eligibility.Reason)),
        forecast_products=int(forecast_lines.SKU.nunique()), forecast_rows=len(forecast_lines),
        positive_forecasts=int((forecast_lines.groupby("SKU").Forecast.sum() > 0).sum()),
        forecast_units=float(forecast_lines.Forecast.sum()),
        training_rows=len(training), risk_rows=len(risk), restock_rows=len(restock), mca_rows=len(ranked),
        positive_restock=int(restock["Recommended Quantity"].gt(0).sum()),
        refund_decisions=dict(Counter(review["Review Decision"])),
        counted_refund_units=float(review.loc[review["Review Decision"].eq("Counted"), "Recorded Units"].sum()),
        post_snapshot_lines=int(pd.to_datetime(persisted.sales_date).gt(date).sum()),
    )
    assert before == protected_hashes()
    checksums = {name: sha(out / (name + ".csv")) for name in file_rows}
    export("tesph_qa_manifest", pd.DataFrame([
        {"dataset": name, "expected_rows": file_rows[name], "file_sha256": checksum,
         "source_sha256": before["final_outputs/prepared_transactions.csv"], "rule_version": SALES_RULE_VERSION}
        for name, checksum in checksums.items()
    ]))
    manifest = {"run_id": run_id, "file_rows": file_rows, "source_and_governed_file_hashes": before,
                "lfs_checks": checked_lfs, "file_sha256": checksums,
                "sqlite_schema": table_columns, "local_validation": raw_stats}
    (out / "local_manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print("Verified package:", out, flush=True)
    print(json.dumps(raw_stats, default=str), flush=True)


if __name__ == "__main__":
    main()
