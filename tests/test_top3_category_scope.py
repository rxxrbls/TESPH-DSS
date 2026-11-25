"""Regression coverage for the approved all-category/Top 3 split."""

from dataclasses import replace

import pandas as pd

from analytics_pipeline import run_analytics_pipeline
from category_scope import build_category_eligibility, selected_categories
from forecasting_pipeline import run_forecasting_pipeline
from methodology_config import ForecastConfig
from prescriptive_pipeline import run_prescriptive_pipeline


def _transactions(categories=("A", "B", "C", "D")) -> pd.DataFrame:
    """24 complete months: four eligible categories with a deterministic order."""

    rows = []
    demand = {"A": 40, "B": 30, "C": 20, "D": 10}
    for category in categories:
        for number, date in enumerate(pd.date_range("2024-01-01", "2025-12-01", freq="MS")):
            quantity = demand.get(category, 1)
            rows.append({
                "Order ID": f"{category}-{number}",
                "Order Status": "Completed",
                "SKU Reference No.": f"SKU-{category}",
                "Product Name": f"Product {category}",
                "product_key": f"key-{category}",
                "final_base_product_name": f"Product {category}",
                "final_category": category,
                "order_date": date,
                "Quantity": quantity,
                "Returned quantity": 0,
                "Deal Price": 10.0,
                "Total Buyer Payment": quantity * 10.0,
                "is_completed": True,
                "is_cancelled": False,
                "is_returned": False,
            })
    return pd.DataFrame(rows)


def _mapping(data: pd.DataFrame) -> pd.DataFrame:
    products = data[["product_key", "SKU Reference No.", "final_base_product_name", "final_category"]].drop_duplicates()
    return products.rename(columns={
        "SKU Reference No.": "SKU",
        "final_base_product_name": "Product",
        "final_category": "Category",
    }).assign(active=True, category_active=True, client_approved=True)


def _forecast_config() -> ForecastConfig:
    return replace(
        ForecastConfig(),
        validation_periods=2,
        tuning_periods=2,
        minimum_training_periods=5,
        ma_windows=(3,),
        es_alphas=(0.5,),
    )


def test_descriptive_keeps_all_categories_while_forecasting_executes_only_selected_top_three():
    transactions = _transactions()
    descriptive = run_analytics_pipeline(transactions)
    assert set(descriptive["product_performance"]["Category"]) == {"A", "B", "C", "D"}

    forecasts = run_forecasting_pipeline(
        transactions,
        mapping=_mapping(transactions),
        config=_forecast_config(),
        coverage_end="2025-12-31",
    )

    eligibility = forecasts["category_eligibility"].set_index("Category")
    assert set(eligibility.index[eligibility["Selected"]]) == {"A", "B", "C"}
    assert set(forecasts["forecast_output"]["Category"]) == {"A", "B", "C"}
    assert forecasts["eligibility"].set_index("Mapped Category").loc["D", "Reason"] == (
        "Outside selected Top 3 eligible category scope"
    )


def test_prescriptive_pipeline_defensively_excludes_an_injected_out_of_scope_forecast():
    transactions = _transactions()
    forecasts = run_forecasting_pipeline(
        transactions,
        mapping=_mapping(transactions),
        config=_forecast_config(),
        coverage_end="2025-12-31",
    )
    injected = forecasts["forecast_output"].copy()
    template = injected.loc[injected["Category"].eq("A")].copy()
    template["SKU"] = "SKU-D"
    template["Product"] = "Product D"
    template["Category"] = "D"
    forecasts = dict(forecasts, forecast_output=pd.concat([injected, template], ignore_index=True))

    stock = pd.DataFrame({
        "product_key": [f"key-{category}" for category in "ABCD"],
        "SKU": [f"SKU-{category}" for category in "ABCD"],
        "Stock": [0.0, 0.0, 0.0, 0.0],
        "stock_as_of": pd.Timestamp("2025-12-31"),
        "match_status": "candidate",
        "mapping_review_required": False,
        "stock_valid": True,
    })
    result = run_prescriptive_pipeline(
        transactions,
        run_analytics_pipeline(transactions),
        forecasts,
        stock,
        as_of="2026-01-01",
    )

    assert set(result["risk_results"]["Category"]) == {"A", "B", "C"}
    assert set(result["recommendation_results"]["Category"]) == {"A", "B", "C"}


def test_category_scope_supports_zero_through_three_eligible_categories_without_forcing_entries():
    for count in range(4):
        data = (
            _transactions(tuple("ABCD"[:count]))
            if count
            else _transactions(("A",)).iloc[0:0]
        )
        eligibility = build_category_eligibility(
            data, coverage_end="2025-12-31"
        )
        assert len(selected_categories(eligibility)) == count


def test_forecast_selection_status_distinguishes_assumed_and_supplied_calendars():
    from pytest import raises
    tx = _transactions()
    kwargs = dict(mapping=_mapping(tx), config=_forecast_config(), coverage_end='2025-12-31')
    assumed = run_forecasting_pipeline(tx, **kwargs)
    assert assumed['selection_status'].iloc[0]['Training Calendar Coverage'] == 'Assumed continuity; not independently confirmed'
    periods = pd.period_range('2024-01-01', '2025-12-31', freq='D')
    confirmed = run_forecasting_pipeline(tx, confirmed_periods=periods, **kwargs)
    assert confirmed['selection_status'].iloc[0]['Training Calendar Coverage'] == 'Confirmed periods supplied'
    pd.testing.assert_frame_equal(assumed['forecast_output'], confirmed['forecast_output'])
    with raises(ValueError, match='Unconfirmed source coverage'):
        run_forecasting_pipeline(tx, confirmed_periods=periods.delete(10), **kwargs)
