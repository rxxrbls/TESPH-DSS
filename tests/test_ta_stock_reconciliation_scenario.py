import numpy as np
import pandas as pd
import pytest

from analytics_calculations import REQUIRED_SOURCE_COLUMNS
from qa.build_ta_stock_reconciliation_scenario import (
    DAYS, END, START, ScenarioConfig, generate_sales, reconcile, scenario_outputs, validate_ledger,
)
from sales_processing import build_processed_sales_table


def _fixture():
    dates = pd.date_range("2023-01-01", START - pd.Timedelta(days=1), freq="3D")
    tx = pd.DataFrame({
        "Order ID": [f"fixture-{i}" for i in range(len(dates))], "Order Status": "Completed",
        "SKU Reference No.": pd.NA, "Product Name": "Fixture variation", "product_key": "fixture-active",
        "final_base_product_name": "Fixture variation", "final_category": "Fixture category",
        "order_date": dates, "Quantity": 2, "Returned quantity": 0, "Deal Price": 1,
        "Total Buyer Payment": 2, "is_completed": True, "is_cancelled": False, "is_returned": False,
    })
    mapping = pd.DataFrame({
        "product_key": ["fixture-active", "fixture-quiet"], "SKU": ["INTERNAL::fixture-active", "INTERNAL::fixture-quiet"],
        "Category": "Fixture category", "Product": ["Fixture variation", "Quiet variation"],
        "active": True, "category_active": True, "client_approved": False, "catalog_active": True,
    })
    crosswalk = pd.DataFrame({
        "source_row": [1, 2, 3], "product_key": ["fixture-active", "fixture-quiet", pd.NA],
        "SKU": [pd.NA, pd.NA, pd.NA], "Stock": [0, 7, 8],
        "match_status": ["candidate", "candidate", "unmatched"], "review_reasons": ["", "", "unmatched"],
        "mapping_review_required": [False, False, True], "stock_valid": True, "stock_as_of": END,
    })
    return tx, mapping, crosswalk


def test_generation_is_reproducible_and_keeps_zero_days():
    tx, mapping, crosswalk = _fixture()
    actual = build_processed_sales_table(tx)
    events = generate_sales(actual, mapping, ScenarioConfig(), "fixture")
    repeated = generate_sales(actual, mapping.iloc[::-1], ScenarioConfig(), "another")
    pd.testing.assert_frame_equal(events.drop(columns="Order ID"), repeated.drop(columns="Order ID"))
    assert events["Order ID"].str.startswith("SYN-TA-fixture-").all()
    assert events["SKU Reference No."].isna().all()
    assert events.Quantity.eq(2).all() and not events.empty
    assert events.order_date.between(START, END).all()
    audit, ledger = reconcile(crosswalk, mapping, events, "fixture")
    assert len(DAYS) == 138 and len(ledger) == 276 and len(audit) == 3
    assert audit.ending_stock_difference.iloc[:2].eq(0).all()
    assert pd.isna(audit.simulated_ending_stock.iloc[2])
    assert ledger.synthetic_units_sold.eq(0).any()
    assert ledger.loc[ledger.product_key.eq("fixture-quiet"), "synthetic_units_sold"].eq(0).all()
    no_events = generate_sales(actual, mapping, ScenarioConfig(event_rate_multiplier=0), "fixture")
    assert no_events.empty
    quiet_audit, _ = reconcile(crosswalk, mapping, no_events, "fixture")
    assert quiet_audit.assumed_beginning_stock.iloc[:2].tolist() == [0, 7]


def test_reconciliation_rejects_wrong_sales_and_impossible_stock_flows():
    tx, mapping, crosswalk = _fixture()
    events = generate_sales(build_processed_sales_table(tx), mapping, ScenarioConfig(), "fixture")
    _, ledger = reconcile(crosswalk, mapping, events, "fixture")
    with pytest.raises(ValueError, match="Duplicate stock movements"):
        validate_ledger(pd.concat([ledger, ledger.iloc[:1]]))
    negative = ledger.copy()
    negative.loc[0, "closing_stock"] = -1
    with pytest.raises(ValueError, match="nonnegative"):
        validate_ledger(negative)
    contradictory = ledger.copy()
    contradictory.loc[0, "synthetic_receipts"] += 1
    with pytest.raises(ValueError, match="conservation"):
        validate_ledger(contradictory)
    with pytest.raises(ValueError, match="duplicate synthetic sales"):
        reconcile(crosswalk, mapping, pd.concat([events, events.iloc[:1]]), "fixture")
    with pytest.raises(ValueError, match="accepted, unique"):
        reconcile(crosswalk, mapping, events.assign(product_key="unmatched"), "fixture")
    with pytest.raises(ValueError, match="Invalid"):
        reconcile(crosswalk, mapping, events.assign(order_date=END + pd.Timedelta(days=1)), "fixture")


def test_offline_pipeline_dates_holdout_and_restock_remain_separate():
    tx, mapping, crosswalk = _fixture()
    before = tx.copy(deep=True)
    actual = build_processed_sales_table(tx)
    events = generate_sales(actual, mapping, ScenarioConfig(), "fixture")
    keys = mapping.product_key
    forecast, decisions, holdout = scenario_outputs(tx, events, crosswalk, mapping, keys)
    pd.testing.assert_frame_equal(before, tx)
    daily = forecast["forecast_output"]
    assert daily.Time.min() == END + pd.Timedelta(days=1)
    assert daily.Time.max() == END + pd.Timedelta(days=7)
    assert daily.Forecast.sum() > 0
    restock = decisions["recommendation_results"]
    assert restock["Current Stock"].tolist() == [0]
    assert restock["Recommended Quantity"].iloc[0] > 0
    assert not decisions["mca_audit"]["MCA Eligible"].any()
    assert holdout.forecast_date.min() == END - pd.Timedelta(days=6)
    assert holdout.forecast_date.max() == END

    # All seven outcomes may change after the earlier cutoff; their predictions must not.
    after_cutoff = events.order_date.gt(END - pd.Timedelta(days=7))
    assert after_cutoff.any()
    altered = events.copy()
    altered.loc[after_cutoff, "Quantity"] += 20
    changed_stock = crosswalk.assign(Stock=[100, 7, 8])
    _, changed, changed_holdout = scenario_outputs(tx, altered, changed_stock, mapping, keys)
    np.testing.assert_allclose(holdout.prediction, changed_holdout.prediction)
    assert changed_holdout.actual.sum() > holdout.actual.sum()
    assert changed["recommendation_results"]["Recommended Quantity"].iloc[0] == 0

    empty = pd.DataFrame(columns=REQUIRED_SOURCE_COLUMNS)
    _, zero_decisions, _ = scenario_outputs(tx, empty, crosswalk, mapping, keys)
    zero = zero_decisions["risk_results"]
    assert zero["Forecast Demand"].eq(0).all()
    assert zero["Stock-Out Risk"].eq("No Forecast Demand").all()
