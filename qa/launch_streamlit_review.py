"""Prepare and serve private, isolated local TESPH-DSS browser review instances."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import monotonic
from uuid import UUID

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REVIEW_ROOT = ROOT / ".artifacts" / "frontend_qa"
DEMO_LABEL = "SYNTHETIC DATA — TA-Directed Demonstration"


def configure_runtime(folder):
    """Redirect database defaults before importing application stores."""
    import etl_config
    from utils import account_store

    etl_config.RUNTIME_DATA_DIR = folder
    etl_config.RUNTIME_DB_PATH = folder / "active_transactions.db"
    account_store.RUNTIME_DIR = folder
    account_store.OPERATIONAL_DB_PATH = folder / "app_account.db"
    account_store.BRANDING_DIR = folder / "branding"
    account_store.LOGO_DIR = account_store.BRANDING_DIR / "logos"


def restore_saved_events(tx, audit, events, manifest):
    """Restore the saved sale lines without drawing new dates, quantities or statuses."""
    from qa.build_ta_stock_reconciliation_scenario import START, END
    from sales_processing import build_processed_sales_table

    included = audit.loc[audit.reconciliation_status.eq("Reconciled conditionally")]
    identity = included.set_index("scenario_variation").product_key
    keys = events.scenario_variation.map(identity)
    dates = pd.to_datetime(events.sale_date, errors="raise")
    units = pd.to_numeric(events.synthetic_units, errors="raise")
    status = events.simulated_status
    prefix = f"SYN-TA-{manifest['scenario_id']}-"
    if (keys.isna().any() or not events.synthetic_order_id.is_unique
            or not events.synthetic_order_id.str.startswith(prefix, na=False).all()
            or not dates.between(START, END).all() or not dates.eq(dates.dt.normalize()).all()
            or not units.gt(0).all() or not units.mod(1).eq(0).all()
            or not status.isin(["Completed", "Order Received"]).all()):
        raise ValueError("Saved scenario events do not match the verified demonstration contract.")
    actual = build_processed_sales_table(tx)
    lower = START - pd.Timedelta(days=manifest["config"]["lookback_days"])
    recent = actual.loc[pd.to_datetime(actual["Sales Date"]).between(lower, START, inclusive="left")]
    prices = pd.to_numeric(recent["Deal Price"], errors="coerce")
    price_profile = recent.assign(price=prices.where(prices.ge(0) & prices.lt(float("inf")))).groupby("product_key").price.median()
    price = keys.map(price_profile).fillna(0)
    catalog_fields = [
        "product_key", "Product Name", "Variation Name", "standardized_product_name",
        "standardized_variation_name", "final_base_product_name", "final_category",
    ]
    catalog = tx[catalog_fields].drop_duplicates("product_key").set_index("product_key")
    restored = catalog.reindex(keys).rename_axis("product_key").reset_index()
    restored = restored.assign(**{
        "Order ID": events.synthetic_order_id, "Order Status": status,
        "Order Creation Date": dates.dt.strftime("%Y-%m-%d"), "order_date": dates.dt.strftime("%Y-%m-%d"),
        "order_year": dates.dt.year, "order_month": dates.dt.month,
        "year_month": dates.dt.strftime("%Y-%m"), "Quantity": units,
        "Returned quantity": 0, "Deal Price": price, "Total Buyer Payment": price * units,
        "Grand Total": price * units, "is_completed": status.eq("Completed"),
        "is_cancelled": False, "is_returned": False, "has_negative_financial_value": False,
        "source_file": "TA synthetic demonstration", "source_folder": "local scenario",
    }).reindex(columns=tx.columns)
    if len(restored) != manifest["synthetic_lines"] or units.sum() != manifest["synthetic_units"]:
        raise ValueError("Saved scenario totals differ from the manifest.")
    if dates.max() != END or pd.to_datetime(tx.order_date).max().normalize() >= START:
        raise ValueError("The saved scenario must end on the stock date and follow the historical prefix.")
    return restored


def seed(folder, scenario, owner):
    from etl import load_final_table
    from etl_config import InventoryConfig, MEASURE_COLUMNS
    from etl_inventory import validate_current_inventory
    from final_etl_handoff import (
        PAYMENT_FIELDS, SHIPPING_FIELDS, create_context_dimension, create_dim_date, create_dim_order, create_fact,
    )
    from qa.build_ta_stock_reconciliation_scenario import END, verified_inputs
    from runtime_data_store import BASELINE_PATH, _empty_batches
    from star_schema_db import load_runtime_snapshot
    from utils.inventory_store import save_active_inventory_snapshot
    from validate_star_schema_db import validate_database

    manifest = json.loads((scenario / "scenario_manifest.json").read_text(encoding="utf-8"))
    if manifest["scenario_id"] != scenario.name:
        raise ValueError("Saved scenario identity mismatch.")
    tx, crosswalk, _, _, _ = verified_inputs()
    events = pd.read_csv(scenario / "synthetic_transactions.csv")
    audit = pd.read_csv(scenario / "stock_reconciliation.csv", dtype={"product_key": "string"})
    restored = restore_saved_events(tx, audit, events, manifest)
    # Numeric zeroes are placeholders for the schema's unsupplied financial fields.
    blank_measures = [key for key in MEASURE_COLUMNS if key in restored and restored[key].isna().all()]
    restored[blank_measures] = 0
    combined = pd.concat((tx, restored), ignore_index=True)
    days = create_dim_date(combined)
    tables = {
        "dim_date": days, "dim_product": load_final_table("dim_product"),
        "dim_order": create_dim_order(combined), "fact_sales": create_fact(combined, days),
        "dim_shipping": create_context_dimension(combined, SHIPPING_FIELDS, "shipping_key", "shp_"),
        "dim_payment": create_context_dimension(combined, PAYMENT_FIELDS, "payment_key", "pay_"),
    }
    dataset_id = f"synthetic-{scenario.name}"
    db = folder / "active_transactions.db"
    load_runtime_snapshot(tables, combined, _empty_batches(), {
        "dataset_id": dataset_id, "baseline_path": str(BASELINE_PATH),
    }, db)
    checks = validate_database(db)
    if not checks or any(row["status"] != "PASS" for row in checks):
        raise ValueError("Demonstration SQLite integrity checks failed.")
    with closing(sqlite3.connect(db)) as conn:
        totals = conn.execute("SELECT count(*), sum(sold_quantity) FROM actual_sales_lines").fetchone()
        added = conn.execute(
            'SELECT count(*), sum("Actual Sales Quantity") FROM processed_sales WHERE "Order ID" LIKE ?',
            (f"SYN-TA-{scenario.name}-%",),
        ).fetchone()
    if totals != (196231, 637844) or added != (218, 488):
        raise ValueError("Demonstration sales failed the saved-baseline reconciliation.")

    from etl_inventory import load_current_inventory
    config = InventoryConfig(stock_as_of=END.date(), stock_definition_confirmed=True)
    inventory = load_current_inventory(config)
    now = datetime.now(timezone.utc).isoformat()
    save_active_inventory_snapshot(
        owner_username=owner, dataset_id=dataset_id, filename="September 9 stock — scenario ending balance",
        stock_as_of=END.date(), uploaded_at=now, validated_at=now, inventory=inventory,
        crosswalk=crosswalk, validation=validate_current_inventory(inventory, config),
    )
    print(f"Isolated demo: {len(checks)} SQLite integrity checks passed; 196,231 lines / 637,844 units.", flush=True)


def warm_decisions(mode, owner):
    """Populate the normal scoped output cache by running the existing pipelines once."""
    from analytics_pipeline import run_analytics_pipeline
    from etl import load_final_table
    from etl_config import InventoryConfig
    from etl_inventory import build_inventory_crosswalk, load_current_inventory, validate_current_inventory
    from forecasting_pipeline import run_forecasting_pipeline
    from mca_refresh import bundled_refund_inputs, refresh_connected
    from prescriptive_pipeline import build_sku_mapping_from_stock_upload
    from runtime_data_store import load_active_state
    from utils.inventory_store import load_active_inventory_snapshot, save_active_inventory_snapshot
    from utils.recommendation_store import dependency_version, load_bundle, save_bundle

    started = monotonic()
    runtime = load_active_state()
    dataset = runtime.dataset_id
    tx = runtime.transactions
    stock_date = pd.Timestamp("2026-09-09")
    stock = load_active_inventory_snapshot(owner, dataset)
    if stock is None:
        if mode != "real" or not runtime.bootstrapped_from_baseline:
            raise ValueError("The isolated transaction and stock authorities must be present.")
        config = InventoryConfig(stock_as_of=stock_date.date(), stock_definition_confirmed=True)
        inventory = load_current_inventory(config)
        crosswalk = build_inventory_crosswalk(inventory, load_final_table("dim_product"), config)
        now = datetime.now(timezone.utc).isoformat()
        metadata = save_active_inventory_snapshot(
            owner_username=owner, dataset_id=dataset, filename="Verified historical stock",
            stock_as_of=stock_date.date(), uploaded_at=now, validated_at=now, inventory=inventory,
            crosswalk=crosswalk, validation=validate_current_inventory(inventory, config),
        )
    else:
        metadata = stock["metadata"]
        crosswalk = stock["crosswalk"]
    snapshot = metadata["snapshot_id"]
    scope = (owner, dataset, snapshot, dependency_version())
    if load_bundle(*scope) is not None:
        print("Matching isolated decision cache already exists.", flush=True)
        return
    print(f"Preparing isolated {mode} forecasts from the active transaction and stock authorities.", flush=True)
    mapping, review = build_sku_mapping_from_stock_upload(tx, crosswalk, stock_as_of=stock_date, as_of=stock_date)
    forecasts = run_forecasting_pipeline(tx, mapping=mapping)
    forecasts["sku_mapping"] = mapping
    forecasts["inventory_review"] = review
    analytics = run_analytics_pipeline(tx)
    refund = bundled_refund_inputs(using_bundled_baseline=mode == "real" and runtime.bootstrapped_from_baseline)
    outputs = refresh_connected(tx, analytics, forecasts, crosswalk, as_of=stock_date, **refund)
    frame = forecasts["forecast_output"]
    expected = (482, "2026-09-10", "2026-09-16") if mode == "synthetic" else (480, "2026-04-25", "2026-05-01")
    if (frame.SKU.nunique(), str(frame.Time.min().date()), str(frame.Time.max().date())) != expected:
        raise ValueError("The forecast population or dates differ from the audited results.")
    outputs["forecast_results"] = forecasts
    outputs["three_criterion_active"] = True
    save_bundle(owner, dataset, snapshot, dependency_version(), outputs)
    print(f"Prepared and persisted {len(frame):,} daily rows in {monotonic() - started:.1f} seconds.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["synthetic", "real"])
    parser.add_argument("--run", required=True, help="Local review run label.")
    parser.add_argument("--scenario", default="6cae56d5-040f-4547-bf5f-96cb9d2b72f9")
    parser.add_argument("--port", type=int, default=8502)
    parser.add_argument("--warm-only", action="store_true", help="Prepare the isolated decision cache without starting another server.")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", args.run):
        parser.error("Use lowercase letters, digits and hyphens in the run label.")
    folder = (REVIEW_ROOT / args.run / args.mode).resolve()
    if folder != REVIEW_ROOT / args.run / args.mode:
        parser.error("The isolated runtime must be directly under the review artifacts.")
    owner = os.environ.get("TESPH_AUTH_USERNAME", "").strip()
    if not owner or not os.environ.get("TESPH_AUTH_PASSWORD", "").strip():
        parser.error("Set TESPH_AUTH_USERNAME and TESPH_AUTH_PASSWORD for the disposable local account.")
    os.chdir(ROOT)
    folder.mkdir(parents=True, exist_ok=True)
    configure_runtime(folder)
    from utils import account_store
    account_store._configured_auth = lambda: {
        "username": owner, "password": os.environ["TESPH_AUTH_PASSWORD"],
    }
    os.environ["TESPH_LOCAL_REVIEW_MODE"] = args.mode
    if args.mode == "synthetic":
        scenario = ROOT / ".artifacts" / "ta_stock_scenarios" / str(UUID(args.scenario))
        marker = folder / "prepared.json"
        expected = {"scenario": scenario.name, "owner": owner}
        if not marker.exists():
            if (folder / "active_transactions.db").exists():
                parser.error("The run is incomplete; use a new run label.")
            seed(folder, scenario, owner)
            marker.write_text(json.dumps(expected), encoding="utf-8")
        elif json.loads(marker.read_text(encoding="utf-8")) != expected:
            parser.error("This run belongs to a different scenario or disposable account.")
        if not (folder / "active_transactions.db").is_file():
            parser.error("The isolated transaction database is missing. Use a new run label.")
        os.environ["TESPH_LOCAL_SCENARIO_ID"] = scenario.name
    if args.warm_only:
        warm_decisions(args.mode, owner)
        return
    from streamlit.web.cli import main as streamlit

    sys.argv = ["streamlit", "run", str(ROOT / "app.py"), "--server.address", "127.0.0.1",
                "--server.port", str(args.port), "--browser.gatherUsageStats", "false"]
    streamlit()


if __name__ == "__main__":
    main()
