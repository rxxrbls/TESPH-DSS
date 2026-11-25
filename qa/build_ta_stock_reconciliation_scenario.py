"""Build an isolated, explicitly synthetic April–September stock scenario."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys
from uuid import uuid4

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytics_calculations import REQUIRED_SOURCE_COLUMNS
from analytics_pipeline import run_analytics_pipeline
from category_scope import build_category_eligibility, selected_categories
from etl import load_final_table, load_prepared_transactions
from etl_config import InventoryConfig
from etl_inventory import build_inventory_crosswalk, load_current_inventory
from forecasting_pipeline import run_forecasting_pipeline
from methodology_config import ForecastConfig
from prescriptive_pipeline import build_sku_mapping_from_stock_upload, run_prescriptive_pipeline
from qa.build_supabase_qa import protected_hashes, sha
from qa.historical_forecast_evaluation import BASELINE_RUN, SELECTION, evaluate_series, summarize
from sales_processing import SALES_RULE_VERSION, build_processed_sales_table
from sku_forecasting import prepare_sku_history

START = pd.Timestamp("2026-04-25")
END = pd.Timestamp("2026-09-09")
DAYS = pd.date_range(START, END)
LABEL = "SYNTHETIC DATA — TA-Directed Inventory Scenario"
ARTIFACT_ROOT = ROOT / ".artifacts" / "ta_stock_scenarios"


@dataclass(frozen=True)
class ScenarioConfig:
    seed: int = 20260909
    lookback_days: int = 365
    event_rate_multiplier: float = 1.0

    def validate(self):
        if self.seed < 0 or self.lookback_days < 1:
            raise ValueError("Use a nonnegative seed and a positive lookback.")
        if not np.isfinite(self.event_rate_multiplier) or self.event_rate_multiplier < 0:
            raise ValueError("The event-rate multiplier must be finite and nonnegative.")


def verified_inputs():
    """Verify the preserved run and read the anchors with the same crosswalk rules."""
    package = ROOT / ".artifacts" / "supabase_qa" / BASELINE_RUN
    baseline = json.loads((package / "local_manifest.json").read_text(encoding="utf-8-sig"))
    hashes = protected_hashes()
    if hashes != baseline["source_and_governed_file_hashes"]:
        raise ValueError("Protected source content differs from the validated baseline.")
    if any(sha(package / (name + ".csv")) != digest for name, digest in baseline["file_sha256"].items()):
        raise ValueError("A preserved QA export differs from its manifest.")
    tx = load_prepared_transactions()
    # This setting permits audit of the workbook quantities. Physical sellability
    # and end-of-day timing are still assumptions for the scenario.
    inventory = InventoryConfig(stock_as_of=END.date(), stock_definition_confirmed=True)
    crosswalk = build_inventory_crosswalk(load_current_inventory(inventory), load_final_table("dim_product"), inventory)
    mapping, review = build_sku_mapping_from_stock_upload(tx, crosswalk, stock_as_of=END, as_of=END)
    active = mapping.loc[mapping.active].copy()
    assert active.product_key.is_unique and active.SKU.is_unique
    return tx, crosswalk, active, review, hashes


def generate_sales(actual, mapping, config, scenario_id):
    """Sample days and integer quantities from pre-gap data, independent of stock."""
    config.validate()
    rng = np.random.default_rng(config.seed)
    dates = pd.to_datetime(actual["Sales Date"])
    lower = START - pd.Timedelta(days=config.lookback_days)
    history = actual.loc[dates.ge(lower) & dates.lt(START)].assign(day=dates)
    volumes = history.groupby(["product_key", "day"])["Actual Sales Quantity"].sum()
    profiles = {key: values.to_numpy() for key, values in volumes.groupby(level=0)}
    prices = pd.to_numeric(history["Deal Price"], errors="coerce").where(lambda value: value.ge(0) & np.isfinite(value))
    unit_prices = history.assign(price=prices).groupby("product_key").price.median().fillna(0)
    parts = []
    for row in mapping.sort_values("product_key").itertuples(index=False):
        quantities = profiles.get(row.product_key, np.array([]))
        if not np.isfinite(quantities).all() or not np.equal(quantities, np.floor(quantities)).all():
            raise ValueError("A historical quantity profile must contain whole units.")
        probability = min(1.0, len(quantities) / config.lookback_days * config.event_rate_multiplier)
        dates_sold = DAYS[rng.random(len(DAYS)) < probability]
        if dates_sold.empty:
            continue
        units = rng.choice(quantities.astype("int64"), size=len(dates_sold))
        statuses = rng.choice(["Completed", "Order Received"], size=len(dates_sold))
        price = float(unit_prices.get(row.product_key, 0.0))
        parts.append(pd.DataFrame({
            "Order Status": statuses, "SKU Reference No.": pd.NA,
            "Product Name": row.Product, "product_key": row.product_key,
            "final_base_product_name": row.Product, "final_category": row.Category,
            "order_date": dates_sold, "Quantity": units, "Returned quantity": 0,
            "Deal Price": price, "Total Buyer Payment": units * price,
            "is_completed": statuses == "Completed", "is_cancelled": False, "is_returned": False,
        }))
    events = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=REQUIRED_SOURCE_COLUMNS)
    events["Order ID"] = [f"SYN-TA-{scenario_id}-{i:08d}" for i in range(1, len(events) + 1)]
    return events[list(REQUIRED_SOURCE_COLUMNS)]


MOVEMENTS = ["synthetic_receipts", "sellable_returns", "positive_adjustments", "other_outflows"]


def validate_ledger(ledger: pd.DataFrame) -> None:
    """Verify independently replayable daily and closing stock conservation."""
    if ledger.duplicated(["product_key", "date"]).any():
        raise ValueError("Duplicate stock movements for a product and date.")
    ordered = ledger.sort_values(["product_key", "date"])
    groups = ordered.groupby("product_key", sort=False)
    if (not groups.size().eq(len(DAYS)).all()
            or not ordered.date.between(START, END).all()
            or not ordered.date.eq(ordered.date.dt.normalize()).all()):
        raise ValueError("Every modeled identity needs a complete, bounded daily stock ledger.")
    columns = ["opening_stock", "closing_stock", "synthetic_units_sold", *MOVEMENTS]
    amounts = ordered[columns].to_numpy(dtype=float)
    if not np.isfinite(amounts).all() or (amounts < 0).any() or not np.equal(amounts, np.floor(amounts)).all():
        raise ValueError("Stock and movements must be nonnegative integers.")
    expected = (ordered.opening_stock + ordered.synthetic_receipts + ordered.sellable_returns
                + ordered.positive_adjustments - ordered.synthetic_units_sold - ordered.other_outflows)
    prior = groups.closing_stock.shift()
    if not expected.eq(ordered.closing_stock).all() or not prior.dropna().eq(ordered.loc[prior.notna(), "opening_stock"]).all():
        raise ValueError("Inventory conservation or carry-forward failed.")
    final = ordered.loc[ordered.date.eq(END)]
    if not groups.recorded_ending_stock.nunique().eq(1).all() or not final.closing_stock.eq(final.recorded_ending_stock).all():
        raise ValueError("Simulated ending stock differs from the September anchor.")


def whole_stock(stock: pd.Series) -> pd.Series:
    return np.isfinite(stock) & stock.ge(0) & stock.mod(1).eq(0)


def reconcile(crosswalk, mapping, events, scenario_id):
    """Account for every stock row and model only accepted, integer-stock identities."""
    if crosswalk.source_row.duplicated().any() or mapping.product_key.duplicated().any():
        raise ValueError("Stock rows and accepted product keys must be unique.")
    dates = pd.to_datetime(events.order_date, errors="coerce")
    units = pd.to_numeric(events.Quantity, errors="coerce")
    if (events["Order ID"].duplicated().any()
            or not events["Order ID"].astype("string").str.startswith(f"SYN-TA-{scenario_id}-", na=False).all()
            or not dates.between(START, END).all() or not dates.eq(dates.dt.normalize()).all()
            or not units.gt(0).all() or not np.isfinite(units).all() or not units.mod(1).eq(0).all()):
        raise ValueError("Invalid or duplicate synthetic sales.")
    audit = crosswalk[["source_row", "product_key", "match_status", "review_reasons", "Stock"]].copy()
    audit = audit.rename(columns={"Stock": "recorded_ending_stock"})
    stock = pd.to_numeric(audit.recorded_ending_stock, errors="coerce")
    accepted = (audit.product_key.isin(mapping.product_key) & audit.match_status.eq("candidate")
                & crosswalk.mapping_review_required.eq(False) & crosswalk.stock_valid.eq(True))
    integral = whole_stock(stock)
    modeled = accepted & integral
    audit["reconciliation_status"] = "Excluded: " + audit.match_status
    audit.loc[accepted & ~integral, "reconciliation_status"] = "Excluded: non-integer or invalid stock anchor"
    audit.loc[audit.match_status.eq("candidate") & ~accepted, "reconciliation_status"] = "Excluded: catalog admission"
    audit.loc[modeled, "reconciliation_status"] = "Reconciled conditionally"
    audit["anchor_evidence"] = "VERIFIED: workbook row"
    audit["flow_evidence"] = np.where(modeled, "ASSUMED: movements; DERIVED: opening and closing", "UNAVAILABLE: safe reconciliation")
    anchors = audit.loc[modeled].set_index("product_key").recorded_ending_stock.astype("int64")
    if not anchors.index.is_unique or not events.product_key.isin(anchors.index).all():
        raise ValueError("Sales require an accepted, unique stock anchor.")
    index = pd.MultiIndex.from_product([anchors.index.sort_values(), DAYS], names=["product_key", "date"])
    sold = events.assign(date=dates, Quantity=units.astype("int64")).groupby(["product_key", "date"]).Quantity.sum()
    ledger = sold.reindex(index, fill_value=0).rename("synthetic_units_sold").reset_index()
    ledger["recorded_ending_stock"] = ledger.product_key.map(anchors)
    ledger[MOVEMENTS] = 0
    totals = ledger.groupby("product_key").synthetic_units_sold
    start = ledger.recorded_ending_stock + totals.transform("sum")
    ledger["closing_stock"] = start - totals.cumsum()
    ledger["opening_stock"] = ledger.closing_stock + ledger.synthetic_units_sold
    validate_ledger(ledger)
    audit["synthetic_units_sold"] = audit.product_key.map(totals.sum()).where(modeled)
    audit["assumed_beginning_stock"] = (stock + audit.synthetic_units_sold).where(modeled)
    audit[MOVEMENTS] = 0
    audit.loc[~modeled, MOVEMENTS] = np.nan
    audit["simulated_ending_stock"] = audit.product_key.map(
        ledger.loc[ledger.date.eq(END)].set_index("product_key").closing_stock
    ).where(modeled)
    audit["ending_stock_difference"] = audit.simulated_ending_stock - stock
    return audit, ledger


def scenario_outputs(tx, events, crosswalk, mapping, modeled_keys):
    """Use a read-only historical prefix and entirely in-memory scenario inputs."""
    settings = ForecastConfig()
    holdout_cutoff = END - pd.Timedelta(days=settings.horizon)
    tx_dates = pd.to_datetime(tx.order_date)
    if tx_dates.isna().any() or tx_dates.ge(START).any():
        raise ValueError("The observed baseline must end before the synthetic gap starts.")
    # No mixed transaction export or application dataset publication.
    prefix = tx[list(REQUIRED_SOURCE_COLUMNS)]
    combined = prefix.copy() if events.empty else pd.concat([prefix, events], ignore_index=True)
    analyzed = mapping.loc[mapping.product_key.isin(modeled_keys) & mapping.product_key.isin(combined.product_key)]
    first = tx_dates.min().normalize()
    forecast = run_forecasting_pipeline(
        combined, mapping=analyzed, coverage_end=END,
        confirmed_periods=pd.period_range(first, END, freq="D"),
    )
    forward = forecast["forecast_output"]
    if not forward.empty:
        expected_dates = list(pd.date_range(END + pd.Timedelta(days=1), periods=settings.horizon))
        if any(group.Time.sort_values().tolist() != expected_dates for _, group in forward.groupby("SKU")):
            raise ValueError("Scenario forecasts must start after the snapshot.")
        analytics = run_analytics_pipeline(combined, coverage_end=END)
        decisions = run_prescriptive_pipeline(combined, analytics, forecast, crosswalk, as_of=END)
        demand = forward.groupby("SKU").Forecast.sum()
        risk = decisions["risk_results"].set_index("SKU").reindex(demand.index)
        expected_stock = crosswalk.loc[crosswalk.product_key.isin(modeled_keys)].set_index("product_key").Stock
        stock_by_sku = analyzed.set_index("SKU").product_key.map(expected_stock)
        np.testing.assert_allclose(risk["Forecast Demand"], demand)
        np.testing.assert_allclose(risk["Current Stock"], stock_by_sku.reindex(demand.index).astype(float))
        restock = decisions["recommendation_results"]
        np.testing.assert_array_equal(restock["Recommended Quantity"],
                                      np.maximum(0, np.ceil(restock["Target Stock Level"] - restock["Current Stock"])))
    else:
        decisions = {name: pd.DataFrame() for name in ("risk_results", "recommendation_results", "mca_audit")}

    categories = selected_categories(build_category_eligibility(
        combined.loc[pd.to_datetime(combined.order_date).le(holdout_cutoff)], coverage_end=holdout_cutoff,
    ))
    # Cohort membership is fixed by the simulation design. No stock quantity,
    # snapshot age, or final-model outputs enter this retrospective fit.
    relevant = combined.product_key.isin(modeled_keys) & combined.final_category.isin(categories)
    history = prepare_sku_history(combined.loc[relevant], settings, coverage_end=END,
                                  confirmed_periods=pd.period_range(first, END, freq="D"))
    observations = []
    for key, group in history.groupby("Product Key", sort=True):
        # The retrospective evaluator groups metrics by SKU. A scenario-local
        # grouping key keeps blank seller references intact.
        rows = evaluate_series(group.assign(SKU=key).sort_values("Time"), holdout_cutoff, settings)
        if rows is not None:
            observations.append(rows.assign(product_key=key))
    holdout = pd.concat(observations, ignore_index=True) if observations else pd.DataFrame()
    return forecast, decisions, holdout


def run(config: ScenarioConfig):
    scenario_id = str(uuid4())
    tx, crosswalk, mapping, _, before = verified_inputs()
    actual = build_processed_sales_table(tx)
    if (len(actual), actual["Actual Sales Quantity"].sum(), tx.product_key.nunique()) != (196013, 637356, 2116):
        raise ValueError("The protected historical baseline does not match its audited sales totals.")
    stock = pd.to_numeric(crosswalk.Stock, errors="coerce")
    safe_keys = crosswalk.loc[whole_stock(stock), "product_key"]
    events = generate_sales(actual, mapping.loc[mapping.product_key.isin(safe_keys)], config, scenario_id)
    processed = build_processed_sales_table(events)
    np.testing.assert_array_equal(processed["Actual Sales Quantity"].to_numpy(), events.Quantity.to_numpy())
    audit, ledger = reconcile(crosswalk, mapping, events, scenario_id)
    modeled = audit.loc[audit.reconciliation_status.eq("Reconciled conditionally"), "product_key"]
    forecast, decisions, holdout = scenario_outputs(tx, events, crosswalk, mapping, modeled)
    if protected_hashes() != before:
        raise ValueError("Protected source files changed while building the scenario.")
    forward = forecast["forecast_output"]
    week = forward.groupby("SKU").Forecast.sum()
    risk = decisions["risk_results"]
    restock = decisions["recommendation_results"]
    selected = holdout.loc[holdout.model.eq(SELECTION)] if not holdout.empty else pd.DataFrame()
    manifest = {
        "scenario_id": scenario_id, "label": LABEL, "config": asdict(config),
        "baseline_run": BASELINE_RUN, "provisional_sales_rule": SALES_RULE_VERSION,
        "first_date": str(START.date()), "snapshot_date": str(END.date()), "days": len(DAYS),
        "snapshot_timing": "ASSUMED end of day; actual time unavailable",
        "source_stock_rows": len(audit), "modeled_products": len(modeled), "exception_rows": len(audit) - len(modeled),
        "reconciliation_counts": audit.reconciliation_status.value_counts().to_dict(),
        "synthetic_lines": len(events), "synthetic_units": int(processed["Actual Sales Quantity"].sum()),
        "products_with_synthetic_sales": int(events.product_key.nunique()),
        "synthetic_zero_sale_product_days": int(ledger.synthetic_units_sold.eq(0).sum()),
        "forecast_products": len(week), "positive_forecast_products": int(week.gt(0).sum()),
        "forecast_units": float(week.sum()), "forecast_days": sorted(forward.Time.dt.strftime("%Y-%m-%d").unique()) if not forward.empty else [],
        "risk_counts": risk["Stock-Out Risk"].value_counts().to_dict() if not risk.empty else {},
        "positive_restock_products": int(restock["Recommended Quantity"].gt(0).sum()) if not restock.empty else 0,
        "restock_units": int(restock["Recommended Quantity"].sum()) if not restock.empty else 0,
        "mca_complete_products": int(decisions["mca_audit"]["MCA Eligible"].sum()) if not risk.empty else 0,
        "holdout_products": int(selected.product_key.nunique()) if not selected.empty else 0,
        "holdout_units": float(selected.actual.sum()) if not selected.empty else 0,
        "holdout_forecast_units": float(selected.prediction.sum()) if not selected.empty else 0,
    }
    product_labels = {key: f"Scenario variation {i:04d}" for i, key in enumerate(sorted(modeled), 1)}
    for frame in (audit, ledger, holdout):
        if "product_key" in frame:
            frame["scenario_variation"] = frame.product_key.map(product_labels)
    sku_labels = mapping.set_index("SKU").product_key.map(product_labels)
    for frame in (forward, risk, restock, decisions["mca_audit"]):
        if "SKU" in frame:
            frame["scenario_variation"] = frame.SKU.map(sku_labels)
    synthetic_export = events[["Order ID", "product_key", "order_date", "Quantity", "Order Status"]].rename(columns={
        "Order ID": "synthetic_order_id", "product_key": "scenario_variation", "order_date": "sale_date",
        "Quantity": "synthetic_units", "Order Status": "simulated_status",
    })
    synthetic_export["scenario_variation"] = synthetic_export.scenario_variation.map(product_labels)
    exports = {
        "synthetic_transactions": synthetic_export, "stock_reconciliation": audit,
        "daily_stock_ledger": ledger, "forecast_daily": forward,
        "forecast_eligibility": forecast["eligibility"], "risk": risk,
        "restock": restock, "mca_availability": decisions["mca_audit"], "synthetic_holdout": holdout,
    }
    exports["aggregate_stock_flow"] = ledger.groupby("date", as_index=False)[
        ["opening_stock", "synthetic_units_sold", "closing_stock"]
    ].sum()
    if not holdout.empty:
        metrics = summarize(holdout.assign(cohort="Scenario synthetic holdout"))
        exports["holdout_metrics"] = metrics
    exports["mca_availability"] = exports["mca_availability"].drop(columns="Approval Status", errors="ignore")
    out = ARTIFACT_ROOT / scenario_id
    out.mkdir(parents=True, exist_ok=False)
    for name, frame in exports.items():
        frame.assign(scenario_id=scenario_id, provenance=LABEL).to_csv(out / f"{name}.csv", index=False)
    (out / "scenario_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=ScenarioConfig.seed)
    parser.add_argument("--lookback-days", type=int, default=ScenarioConfig.lookback_days)
    parser.add_argument("--event-rate-multiplier", type=float, default=ScenarioConfig.event_rate_multiplier)
    args = parser.parse_args()
    run(ScenarioConfig(**vars(args)))
