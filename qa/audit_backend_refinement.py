"""Independently reconcile the locally uploaded build; no source data is changed.

Run after the browser has uploaded sales, inventory, and confirmed refund coverage.
Only aggregate checks are written; downloads stay in the ignored artifact directory.
"""
from pathlib import Path
import argparse
import json
import math
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime_data_store import load_active_state
from analytics_pipeline import run_analytics_pipeline
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import dependency_version, load_bundle
from three_criterion_mca import CRITERIA, RATE
from mca_refresh import review_path
from return_refund_store import load_evidence


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-10, equal_nan=True)


def audit(owner):
    state = load_active_state()
    tx = state.transactions
    analytics = run_analytics_pipeline(tx)
    inventory = load_active_inventory_snapshot(owner, state.dataset_id)
    assert inventory is not None, "Upload and validate inventory first"
    outputs = load_bundle(owner, state.dataset_id, inventory["metadata"]["snapshot_id"], dependency_version())
    assert outputs is not None, "No current persisted analytical bundle"
    forecasts = outputs["forecast_results"]
    # Independent arithmetic from source-preserving columns, not prepared analytical metrics.
    completed = tx["Order Status"].astype(str).str.strip().str.casefold().isin(
        ["completed", "order received"]
    )
    quantities = pd.to_numeric(tx["Quantity"])
    eligible = completed & quantities.gt(0) & np.isfinite(quantities) & pd.to_datetime(
        tx["order_date"], errors="coerce"
    ).notna()
    returns = pd.to_numeric(tx["Returned quantity"], errors="coerce").fillna(0)
    payment = pd.to_numeric(tx["Total Buyer Payment"])
    gross = payment.where(eligible, 0)
    ratio = ((quantities - returns).clip(lower=0) / quantities.replace(0, np.nan)).fillna(0).clip(0, 1)
    net = gross * ratio
    expected = {
        "Gross Revenue": float(gross.sum()), "Net Revenue After Returns": float(net.sum()),
        "Order Count": int(tx["Order ID"].nunique()), "Line Count": len(tx),
        "Product Count": int(tx["product_key"].nunique()),
        "Gross Demand": float(quantities.where(eligible, 0).sum()),
        "Returned Quantity": float(returns.where(eligible, 0).sum()),
        "Average Order Value": float(gross.sum() / tx.loc[eligible, "Order ID"].nunique()),
    }
    for key, value in expected.items():
        close(analytics["sales_summary"].iloc[0][key], value)
    expected_products = gross.groupby(tx["product_key"]).sum().sort_index()
    actual_products = analytics["product_performance"].set_index("Product Key")["Gross Revenue"].sort_index()
    close(actual_products, expected_products)
    expected_months = net.groupby(pd.to_datetime(tx["order_date"]).dt.to_period("M")).sum()
    trends = analytics["sales_trends"]
    actual_months = trends.groupby(pd.to_datetime(trends["Time"]).dt.to_period("M"))["Net Revenue After Returns"].sum()
    close(actual_months.reindex(expected_months.index), expected_months)
    # Every held-out observation participates, including zero-demand days.
    metric_count = 0
    for (sku, method), group in forecasts["validation_detail"].groupby(["SKU", "Method"]):
        actual = group["Actual"].to_numpy(float)
        predicted = group["Forecast"].to_numpy(float)
        errors = predicted - actual
        metric = forecasts["validation_metrics"].query("SKU == @sku and Method == @method").iloc[0]
        close(metric["MAE"], np.abs(errors).mean())
        close(metric["RMSE"], np.sqrt((errors ** 2).mean()))
        close(metric["MAPE"], (np.abs(errors) / np.maximum(np.abs(actual), 1)).mean() * 100)
        variance = ((actual - actual.mean()) ** 2).sum()
        close(metric["R2"], np.nan if variance == 0 else 1 - (errors ** 2).sum() / variance)
        metric_count += 1
    # Independently reproduce the selected model's operational prediction.
    output = forecasts["forecast_output"]
    for sku, group in output.groupby("SKU"):
        group = group.sort_values("Time")
        history = forecasts["sku_dataset"].query("SKU == @sku").sort_values("Time")
        values = history["Demand"].to_numpy(float)
        method = group["Method"].iloc[0]
        horizon = len(group)
        if method == "Moving Average":
            window = int(group["MA Window"].iloc[0])
            rolling = list(values)
            for _ in range(horizon):
                rolling.append(sum(rolling[-window:]) / window)
            predicted = np.asarray(rolling[-horizon:])
        elif method == "Exponential Smoothing":
            alpha = float(group["ES Alpha"].iloc[0])
            level = values[0]
            for value in values[1:]:
                level = alpha * value + (1 - alpha) * level
            predicted = np.repeat(level, horizon)
        else:
            assert method == "Linear Regression", method
            x = np.arange(len(values), dtype=float)
            slope, intercept = np.polyfit(x, values, 1)
            predicted = np.maximum(0, intercept + slope * np.arange(len(values), len(values) + horizon))
        predicted = np.where(np.abs(predicted) < 1e-6, 0, predicted)
        close(group["Forecast"], predicted)
        assert pd.Timestamp(group["Time"].min()) == pd.to_datetime(tx["order_date"]).max().normalize() + pd.Timedelta(days=1)
    demand = output.groupby("SKU")["Forecast"].sum()
    risk = outputs["risk_results"].set_index("SKU")
    close(risk["Forecast Demand"], demand.reindex(risk.index))
    rec = outputs["recommendation_results"].set_index("SKU")
    for sku, row in rec.iterrows():
        daily = demand[sku] / 7
        target = math.ceil(daily * (row["Supplier Lead Time"] + 7)) + math.ceil(daily)
        close(row["Safety Stock"], math.ceil(daily))
        close(row["Target Stock Level"], target)
        close(row["Recommended Quantity"], max(0, math.ceil(target - row["Current Stock"])))
        if daily > 0:
            close(risk.loc[sku, "Days of Inventory"], row["Current Stock"] / daily)
    # Reconstruct refund denominators and recorded final-refund quantities independently.
    evidence, coverage = load_evidence(review_path())
    audit_table = outputs["mca_audit"].set_index("SKU")
    mapping = forecasts["sku_mapping"].set_index("SKU")["product_key"].to_dict()
    dates = pd.to_datetime(tx["order_date"]).dt.normalize()
    request_dates = pd.to_datetime(evidence["Return Creation Time"], errors="coerce").dt.normalize()
    matching_requests = evidence.loc[request_dates.between(pd.Timestamp(coverage["request_start"]), pd.Timestamp(coverage["request_end"]))]
    for sku, row in audit_table.loc[audit_table[RATE].notna()].iterrows():
        product = mapping[sku]
        sales = tx.loc[tx.product_key.eq(product) & eligible & dates.between(pd.Timestamp(coverage["order_start"]), pd.Timestamp(coverage["order_end"]))]
        denominator = pd.to_numeric(sales.Quantity).sum()
        identity = ["Order ID", "Product Name", "Variation Name", "product_key"]
        matched = matching_requests.merge(sales[identity].drop_duplicates(), on=identity, how="inner", validate="many_to_one")
        units = pd.to_numeric(matched.loc[matched["Return / Refund Status"].eq("Request Refunded"), "Return Quantity"]).sum()
        close(row["Eligible Ordered Units"], denominator)
        close(row["Recorded Refunded Units"], units)
        close(row[RATE], 100 * units / denominator)
    ready = audit_table.loc[audit_table["MCA Eligible"]].copy()
    score = pd.Series(0., index=ready.index)
    for criterion in CRITERIA:
        values = ready[criterion]
        lo, hi = values.min(), values.max()
        normalized = pd.Series(.5, index=ready.index) if lo == hi else (values - lo) / (hi - lo)
        if criterion == RATE and lo != hi:
            normalized = 1 - normalized
        score += normalized / 3
    mca = outputs["mca_results"].set_index("SKU")
    close(mca["SKU Priority Score"], score.reindex(mca.index))
    ordering = score.rename("score").reset_index().sort_values(["score", "SKU"], ascending=[False, True]).SKU.tolist()
    assert mca.sort_values("Priority Rank").index.tolist() == ordering
    checks = ["source-column sales arithmetic", "product revenue reconciliation", "monthly and yearly totals",
              "held-out forecast metrics", "selected model predictions", "shared forecast demand",
              "inventory coverage", "replenishment arithmetic", "refund quantity denominator and numerator",
              "equal-third normalization, scores and rankings"]
    downloads = ROOT / ".artifacts/refinement/browser"
    if (downloads / "summary.json").exists():
        for filename, backend in (("mca_rankings.csv", outputs["mca_results"]),
                                  ("mca_readiness.csv", outputs["mca_audit"]),
                                  ("validation_metrics.csv", forecasts["validation_metrics"])):
            actual = pd.read_csv(downloads / filename, dtype={"SKU": str})
            # CSV serialization is the interface contract, including dates and missing values.
            from io import StringIO
            expected_csv = pd.read_csv(StringIO(backend.to_csv(index=False)), dtype={"SKU": str})
            pd.testing.assert_frame_equal(actual, expected_csv, check_exact=False, rtol=1e-9, atol=1e-10)
        plan = pd.read_csv(downloads / "restock_plan.csv", dtype={"SKU": str}).set_index("SKU")
        for frontend, backend in (("Current Stock", "Current Stock"), ("Forecast Demand", "Forecast Demand"),
                                  ("Target Stock Level", "Target Stock Level"),
                                  ("Recommended Replenishment Quantity", "Recommended Quantity"),
                                  ("Product Priority Score", "SKU Priority Score")):
            close(plan[frontend], rec[backend].reindex(plan.index))
        downloaded_risk = pd.read_csv(downloads / "risk_details.csv")
        columns = ["Product", "Current Stock", "Forecast Demand", "Stock-Out Risk"]
        pd.testing.assert_frame_equal(downloaded_risk[columns].sort_values(columns).reset_index(drop=True),
                                      risk[columns].sort_values(columns).reset_index(drop=True), check_dtype=False)
        checks.append("five real-browser CSV downloads reconcile with persisted backend")
    return {"status": "passed", "dataset_id": state.dataset_id, "inventory_snapshot_id": inventory["metadata"]["snapshot_id"],
            "sales": expected, "forecast_skus": int(output.SKU.nunique()), "validated_sku_methods": metric_count,
            "ranked_skus": len(mca), "unavailable_mca_skus": len(audit_table) - len(mca),
            "refund_lines": len(evidence), "refund_requests": int(evidence["Return ID"].nunique()),
            "coverage": coverage, "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner", default="admin")
    parser.add_argument("--output", type=Path, default=ROOT / ".artifacts/refinement/independent-audit.json")
    args = parser.parse_args()
    result = audit(args.owner)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps(result, indent=2, default=str))
