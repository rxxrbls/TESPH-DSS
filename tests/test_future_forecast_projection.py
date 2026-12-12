"""Unit and Streamlit AppTest regression tests for Future Demand Forecasting."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from test_downstream_page_rendering import _populated_session
from utils import components, state
from utils.future_forecast_projection import (
    AUTO_MODEL_LABEL,
    HORIZON_CONFIG,
    MODEL_CHOICES,
    build_future_forecast_projection,
)

PAGES = Path(__file__).resolve().parents[1] / "pages"


def _seasonal_history_transactions(*, include_dormant_partial_april: bool = True) -> pd.DataFrame:
    """Create 30 months of realistic seasonal qualifying sales across 3 eligible + 1 excluded category."""
    rows: list[dict[str, object]] = []
    # 2023-10 through 2026-03 = 30 complete months with clear Q4 peak seasonality
    months = pd.date_range("2023-10-01", "2026-03-01", freq="MS")
    order_seq = 1
    catalog = [
        ("P-A1", "SKU-A1", "Ceramic Mug", "White", "Kitchenware", 180.0, 24.0),
        ("P-A2", "SKU-A2", "Glass Pitcher", "Clear", "Kitchenware", 320.0, 14.0),
        ("P-B1", "SKU-B1", "Storage Bin", "Large", "Home Organization", 250.0, 18.0),
        ("P-C1", "SKU-C1", "Desk Lamp", "Warm", "Lighting", 420.0, 12.0),
        ("P-D1", "SKU-D1", "Excluded Novelty", "Red", "Excluded Category", 150.0, 9.0),
    ]
    for m_idx, month_start in enumerate(months):
        season_mult = 1.45 if month_start.month in (11, 12) else 0.85 if month_start.month in (1, 2) else 1.0
        growth_mult = 1.0 + 0.012 * m_idx
        for pkey, sku, pname, var, cat, price, base_qty in catalog:
            # Spread across 3 active days per month so daily mode also has real signal
            for day_offset, share in ((4, 0.35), (14, 0.35), (24, 0.30)):
                qty = max(1, int(round(base_qty * season_mult * growth_mult * share)))
                rows.append(
                    {
                        "Order ID": f"ORD-{order_seq}",
                        "Order Status": "Completed",
                        "SKU Reference No.": sku,
                        "Product Name": pname,
                        "product_key": pkey,
                        "final_base_product_name": pname,
                        "standardized_variation_name": var,
                        "final_category": cat,
                        "order_date": month_start + pd.Timedelta(days=day_offset),
                        "Quantity": qty,
                        "Returned quantity": 0,
                        "Deal Price": price,
                        "Total Buyer Payment": qty * price,
                        "is_completed": True,
                        "is_cancelled": False,
                        "is_returned": False,
                    }
                )
                order_seq += 1

    if include_dormant_partial_april:
        # Simulate the Apr 24, 2026 baseline pattern where trailing rows are non-qualifying (To Ship)
        rows.append(
            {
                "Order ID": f"ORD-{order_seq}",
                "Order Status": "To Ship",
                "SKU Reference No.": "SKU-A1",
                "Product Name": "Ceramic Mug",
                "product_key": "P-A1",
                "final_base_product_name": "Ceramic Mug",
                "standardized_variation_name": "White",
                "final_category": "Kitchenware",
                "order_date": pd.Timestamp("2026-04-24"),
                "Quantity": 2,
                "Returned quantity": 0,
                "Deal Price": 180.0,
                "Total Buyer Payment": 360.0,
                "is_completed": False,
                "is_cancelled": False,
                "is_returned": False,
            }
        )
    return pd.DataFrame(rows)


def test_monthly_future_projection_bridges_dormant_export_into_upcoming_future():
    tx = _seasonal_history_transactions(include_dormant_partial_april=True)
    eligible = ("Kitchenware", "Home Organization", "Lighting")
    bundle = build_future_forecast_projection(
        tx,
        eligible,
        horizon_key="6m",
        selected_model=AUTO_MODEL_LABEL,
        anchor_mode="upcoming",
        today=date(2026, 12, 12),
    )

    assert bundle.status == "ready"
    assert bundle.metadata["excluded_partial_month"] == "April 2026"
    assert bundle.metadata["history_end"] == date(2026, 3, 1)
    assert bundle.metadata["has_gap_bridge"] is True
    assert bundle.metadata["gap_steps"] == 8  # Apr 2026 .. Nov 2026
    assert bundle.metadata["future_start"] == date(2026, 12, 1)
    assert bundle.metadata["future_end"] == date(2027, 5, 1)

    # Strictly scoped to eligible Top 3 categories (Excluded Category never leaks)
    assert set(bundle.category_summary["Category"]) == set(eligible)
    assert "Excluded Category" not in set(bundle.product_projections["Category"])

    # Positive real predictions (never collapsed to zero)
    fut = bundle.chart_series.loc[bundle.chart_series["Segment"].eq("Future Forecast")]
    assert len(fut) == 6
    assert (fut["Demand"] > 0).all()
    assert (fut["Low"] >= 0).all()
    assert (fut["Low"] <= fut["Demand"]).all()
    assert (fut["Demand"] <= fut["High"]).all()
    assert (fut["ProjectedSales"] > 0).all()

    # Category shares sum cleanly to 100% and reconcile with product projections
    assert bundle.category_summary["SharePct"].sum() == pytest.approx(100.0, rel=1e-4)
    assert bundle.product_projections["ProjectedUnits"].sum() == pytest.approx(
        bundle.category_summary["FutureUnits"].sum(), rel=1e-3
    )

    # All 5 TA-approved models evaluated per category on 30-month seasonal history
    assert set(bundle.model_validation["Model"]) == set(MODEL_CHOICES) - {AUTO_MODEL_LABEL}


@pytest.mark.parametrize("horizon_key", list(HORIZON_CONFIG.keys()))
@pytest.mark.parametrize("model_name", list(MODEL_CHOICES))
def test_all_horizons_and_models_produce_finite_nonnegative_future_forecasts(horizon_key, model_name):
    tx = _seasonal_history_transactions(include_dormant_partial_april=True)
    eligible = ("Kitchenware", "Home Organization", "Lighting")
    bundle = build_future_forecast_projection(
        tx,
        eligible,
        horizon_key=horizon_key,
        selected_model=model_name,
        anchor_mode="post_export",
        today=date(2026, 12, 12),
    )

    assert bundle.status == "ready"
    fut = bundle.chart_series.loc[bundle.chart_series["Segment"].eq("Future Forecast")]
    expected_steps = int(HORIZON_CONFIG[horizon_key]["steps"])
    assert len(fut) == expected_steps
    assert np.isfinite(fut["Demand"]).all()
    assert (fut["Demand"] >= 0).all()
    assert (fut["Low"] <= fut["Demand"] + 1e-9).all()
    assert (fut["Demand"] <= fut["High"] + 1e-9).all()
    assert fut["Demand"].sum() > 0


def test_upcoming_daily_projection_shifts_cleanly_past_large_gap():
    tx = _seasonal_history_transactions(include_dormant_partial_april=True)
    bundle = build_future_forecast_projection(
        tx,
        ("Kitchenware",),
        horizon_key="14d",
        anchor_mode="upcoming",
        today=date(2026, 12, 12),
    )
    assert bundle.status == "ready"
    assert bundle.metadata["daily_calendar_shifted"] is True
    assert bundle.metadata["future_start"] == date(2026, 12, 13)
    assert bundle.metadata["future_end"] == date(2026, 12, 26)
    fut = bundle.chart_series.loc[bundle.chart_series["Segment"].eq("Future Forecast")]
    assert len(fut) == 14
    assert fut["Demand"].sum() > 0


def test_unavailable_and_minimal_transactions_fail_gracefully():
    minimal = pd.DataFrame({"Order ID": ["O-1"]})
    bundle = build_future_forecast_projection(minimal, ("Kitchenware",))
    assert bundle.status == "unavailable"
    assert bundle.chart_series.empty


def test_demand_forecast_page_renders_future_tab_without_mutating_governed_state(monkeypatch):
    seed = _populated_session()
    tx = _seasonal_history_transactions(include_dormant_partial_april=True)
    seed["prepared_transactions"] = tx
    eligible_df = pd.DataFrame(
        {
            "Category": ["Kitchenware", "Home Organization", "Lighting", "Excluded Category"],
            "Eligible": [True, True, True, False],
            "Selected": [True, True, True, False],
        }
    )
    seed["forecast_results"]["category_eligibility"] = eligible_df
    seed["forecast_results"]["selection_status"] = pd.DataFrame(
        {"History Coverage End": [date(2026, 4, 24)]}
    )
    # Deliberately supply all-zero saved 7-day baseline (reproducing Apr 24 baseline)
    seed["forecast_results"]["forecast_output"] = pd.DataFrame(
        [
            {
                "SKU": "SKU-A1",
                "Product": "Ceramic Mug",
                "Category": "Kitchenware",
                "Time": pd.Timestamp("2026-04-25") + pd.Timedelta(days=d),
                "Forecast": 0.0,
                "Method": "Moving Average",
            }
            for d in range(7)
        ]
    )
    original_fc = seed["forecast_results"]["forecast_output"].copy()

    monkeypatch.setattr(components, "guard_protected_page", lambda: None)
    monkeypatch.setattr(state, "ensure_derived_outputs_for_active_dataset", lambda **kwargs: None)
    monkeypatch.setattr(state, "ensure_prescriptive_results_loaded", lambda: "ready")
    monkeypatch.setattr(state.st, "page_link", lambda *args, **kwargs: None)

    app = AppTest.from_file(PAGES / "demand_forecast.py", default_timeout=30)
    for k, v in seed.items():
        app.session_state[k] = v
    app.run()

    assert not app.exception
    html_text = "\n".join(str(e.value) for e in [*app.markdown, *app.get("html")])
    assert "PREDICTIVE OUTLOOK" in html_text
    assert "Projected Future Demand" in html_text
    assert "Product Future Forecast" in html_text
    assert "Ceramic Mug" in html_text
    assert "Excluded Novelty" not in html_text
    # Governed 7-day saved forecast_output must remain completely untouched
    pd.testing.assert_frame_equal(app.session_state["forecast_results"]["forecast_output"], original_fc)
    # Saved tab date picker remains app.date_input[0]
    assert app.date_input[0].value == date(2026, 4, 24)
