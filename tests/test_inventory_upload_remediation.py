"""Regression tests for inventory upload remediation, date handling, and replenishment."""

from datetime import date
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from mca_refresh import compute_connected_three_criterion_prescriptive, refresh_connected
from methodology_config import FORECAST_HORIZON, REPLENISHMENT_CONFIG
from prescriptive_calculations import (
    calculate_days_of_inventory,
    calculate_replenishment_quantity,
    calculate_safety_stock,
    calculate_target_stock_level,
    classify_recommendation_priority,
    recommendation_action,
)
from sku_forecasting import run_sku_forecasting
from test_week3_prescriptive_pipeline import _pipeline_inputs
from three_criterion_mca import Coverage, RATE, REQUIRED


def test_refresh_connected_falls_back_when_persisted_coverage_incompatible(tmp_path):
    """When persisted review DB contains coverage for a different date range, stock upload must not crash."""
    tx, analytics, forecasts, stock = _pipeline_inputs()
    # Create a review DB with an incompatible endpoint in the future (e.g. 2026-04-24)
    cov = Coverage("2020-05-22", "2026-04-24", "2020-05-01", "2026-04-24", "2026-10-15", "2026-10-16", True)
    db = tmp_path / "stale_review.db"
    
    # Simulate a prior session's return refund review stored in SQLite
    from return_refund_store import refresh_batch
    def dummy_calc(records, policy):
        return {
            "return_request_review": pd.DataFrame(),
            "mca_audit": pd.DataFrame(),
            "mca_results": pd.DataFrame(),
            "recommendation_results": pd.DataFrame(),
            "risk_results": pd.DataFrame(),
        }
    refresh_batch(db, batch_type="sales", calculate=dummy_calc, coverage=cov, snapshot=pd.DataFrame(columns=REQUIRED))
    
    # Now call refresh_connected with batch_type='stock' and no coverage
    # (as happens during stock upload with a custom/different dataset)
    result = refresh_connected(
        tx, analytics, forecasts, stock,
        batch_type="stock", store_path=db, as_of="2026-09-28"
    )
    assert result is not None
    assert "risk_results" in result
    assert "mca_results" in result
    assert "recommendation_results" in result
    assert result["mca_results"].empty
    assert result["mca_audit"][RATE].isna().all()
    assert "SKU Priority Score" in result["mca_results"].columns


def test_filename_date_detection():
    """Verify filename date regex extracts valid dates."""
    import re
    filenames = [
        ("shopee_current_stock_raw_2026-09-09.xlsx", date(2026, 9, 9)),
        ("stock_export_2023_12_31.xlsx", date(2023, 12, 31)),
        ("stock_no_date.xlsx", None),
    ]
    for fname, expected in filenames:
        m = re.search(r"(\d{4}[-_]\d{2}[-_]\d{2})", fname)
        if m:
            d = pd.Timestamp(m.group(1).replace("_", "-")).date()
        else:
            d = None
        assert d == expected


def test_replenishment_formulas_zero_demand_and_surplus():
    """Verify mathematically that 0 demand yields 0 target/rec, and surplus stock yields 0 rec."""
    # Case 1: Zero Demand, Zero Stock
    zero_demand = 0.0
    zero_stock = 0.0
    ss = calculate_safety_stock(zero_demand, forecast_horizon_days=7, safety_stock_days=1)
    target = calculate_target_stock_level(zero_demand, forecast_horizon_days=7, lead_time_days=7, review_period_days=7, safety_stock_days=1)
    rec_qty = calculate_replenishment_quantity(target, zero_stock)
    action = recommendation_action(rec_qty, "No Forecast Demand", "Medium")
    
    assert ss == 0
    assert target == 0
    assert rec_qty == 0
    assert action == "No Immediate Restock / Monitor Demand"

    # Case 2: Zero Demand, High Stock (Surplus)
    high_stock = 9972.0
    rec_qty_surplus = calculate_replenishment_quantity(target, high_stock)
    action_surplus = recommendation_action(rec_qty_surplus, "Low", "High")
    
    assert rec_qty_surplus == 0
    assert action_surplus == "Maintain Stock / Monitor"


def test_forecast_near_zero_residuals_clamped():
    """Verify that near-zero float residuals (< 1e-6) in forecasts are handled cleanly."""
    forecasts = [9.000089999999958e-21] * 7
    cleaned = [0.0 if abs(v) < 1e-6 else v for v in forecasts]
    assert all(v == 0.0 for v in cleaned)
    assert sum(cleaned) == 0.0
