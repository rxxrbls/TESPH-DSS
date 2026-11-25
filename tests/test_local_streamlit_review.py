import pandas as pd
import pytest

from qa.launch_streamlit_review import restore_saved_events
from utils import analytics_display


def test_saved_sale_restores_original_variation_with_no_buyer_data():
    tx = pd.DataFrame({
        "product_key": ["fixture-key"], "Product Name": ["Fixture"], "Variation Name": ["Variant"],
        "standardized_product_name": ["fixture"], "standardized_variation_name": ["variant"],
        "final_base_product_name": ["Fixture"], "final_category": ["Fixture category"],
        "Order ID": ["fixture-order"], "Order Status": ["Completed"],
        "Order Creation Date": ["2026-04-24"], "order_date": ["2026-04-24"],
        "Deal Price": [5], "Total Buyer Payment": [10], "Quantity": [2],
        "Returned quantity": [0], "Username (Buyer)": ["fixture-buyer"], "SKU Reference No.": ["fixture-sku"],
    })
    audit = pd.DataFrame({
        "scenario_variation": ["Fixture alias"], "product_key": ["fixture-key"],
        "reconciliation_status": ["Reconciled conditionally"],
    })
    events = pd.DataFrame({
        "scenario_variation": ["Fixture alias"], "synthetic_order_id": ["SYN-TA-fixture-0001"],
        "sale_date": ["2026-09-09"], "synthetic_units": [3], "simulated_status": ["Order Received"],
    })
    manifest = {
        "scenario_id": "fixture", "synthetic_lines": 1, "synthetic_units": 3,
        "config": {"lookback_days": 365},
    }
    result = restore_saved_events(tx, audit, events, manifest).iloc[0]
    assert result["product_key"] == "fixture-key"
    assert result["order_date"] == "2026-09-09"
    assert result["Quantity"] == 3 and result["Total Buyer Payment"] == 15
    assert pd.isna(result["Username (Buyer)"]) and pd.isna(result["SKU Reference No."])
    assert tx["Quantity"].iloc[0] == 2
    with pytest.raises(ValueError, match="scenario events"):
        restore_saved_events(tx, audit, events.assign(simulated_status="Delivered"), manifest)


def test_dashboard_trend_labels_each_observed_month_once(monkeypatch):
    captured = []
    monkeypatch.setattr(analytics_display.st, "vega_lite_chart",
                        lambda frame, spec, **kwargs: captured.append(spec))
    months = pd.date_range("2026-04-01", "2026-09-01", freq="MS")
    trend = pd.DataFrame({"Time": months.repeat(2), "Category": ["A", "B"] * 6,
                          "Net Revenue After Returns": 1, "Gross Demand": 2})
    assert analytics_display.render_sales_trend(trend)
    axis = captured[0]["encoding"]["x"]
    assert axis["scale"] == {"type": "utc"}
    assert axis["axis"]["values"] == [
        {"year": 2026, "month": month, "date": 1, "utc": True} for month in range(4, 10)
    ]
