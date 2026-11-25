"""Accuracy regressions from the November backend refinement audit."""
from dataclasses import replace

import pandas as pd
import pytest

from analytics_calculations import prepare_transactions
from mca_refresh import compute_connected_three_criterion_prescriptive
from prescriptive_pipeline import run_prescriptive_pipeline
from three_criterion_mca import Coverage, RATE, REQUIRED
from test_week3_prescriptive_pipeline import _pipeline_inputs


def covered_inputs():
    tx, analytics, forecast, stock = _pipeline_inputs()
    tx["Variation Name"] = ""
    coverage = Coverage("2026-09-01", "2026-09-02", "2026-09-01", "2026-09-02",
                        "2026-10-15", "2026-10-16", True)
    refund = pd.DataFrame([{
        "Return ID": "R1", "Order ID": "O1", "Product Name": "Item A",
        "Variation Name": "", "product_key": "P1", "Return Creation Time": "2026-09-02",
        "Return / Refund Status": "Request Refunded", "Return Quantity": 2,
        "Return/Refund Solution": "Refund Only", "Refund Completed Time": "",
    }])
    return tx, analytics, forecast, stock, coverage, refund


def test_recorded_quantity_baseline_and_all_downstream_forecast_totals():
    tx, analytics, forecast, stock, coverage, refund = covered_inputs()
    result = run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of="2026-09-28",
                                      mca_coverage=coverage, mca_return_snapshot=refund)
    rows = result["mca_results"].set_index("SKU")
    # Recorded refund quantity (2) differs deliberately from sales returned units (1).
    assert rows.loc["SKU-A", RATE] == 40
    assert rows.loc["SKU-B", RATE] == 0
    assert rows.loc["SKU-A", "SKU Priority Score"] == 0
    assert rows.loc["SKU-B", "SKU Priority Score"] == 1
    expected = {"SKU-A": 14., "SKU-B": 70.}
    assert rows["Forecasted Demand"].to_dict() == expected
    assert result["risk_results"].set_index("SKU")["Forecast Demand"].to_dict() == expected
    assert result["recommendation_results"].set_index("SKU")["Forecast Demand"].to_dict() == expected


def test_no_coverage_never_reuses_supplied_scores_or_sales_return_units(tmp_path):
    tx, analytics, forecast, stock = _pipeline_inputs()
    stale = {"mca_results": pd.DataFrame({"SKU": ["STALE"], "SKU Priority Score": [1.]})}
    result = compute_connected_three_criterion_prescriptive(
        tx, analytics, forecast, stock, base_prescriptive=stale,
        store_path=tmp_path / "review.db", as_of="2026-09-28")
    assert result["mca_results"].empty
    assert result["mca_audit"][RATE].isna().all()
    assert len(result["risk_results"]) == len(result["recommendation_results"]) == 2


def test_unconfirmed_coverage_does_not_turn_missing_refunds_into_zero():
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    result = run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of="2026-09-28",
        mca_coverage=replace(coverage, established=False),
        mca_return_snapshot=pd.DataFrame(columns=REQUIRED))
    assert result["mca_results"].empty
    assert result["mca_audit"][RATE].isna().all()


def test_sensitivity_cannot_replace_baseline():
    tx, analytics, forecast, stock, coverage, refund = covered_inputs()
    with pytest.raises(ValueError, match="sensitivity"):
        run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of="2026-09-28",
            mca_coverage=coverage, mca_return_snapshot=refund, mca_weight_scenario="volume_quality")


def test_mismatched_forecast_endpoint_cannot_publish_partly_recalculated_results():
    tx, analytics, forecast, stock, coverage, refund = covered_inputs()
    forecast["forecast_output"].loc[forecast["forecast_output"].SKU.eq("SKU-B"), "Time"] += pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="Forecast horizon must start"):
        run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of="2026-09-28",
            mca_coverage=coverage, mca_return_snapshot=refund)


def test_large_same_shape_correction_invalidates_analytical_cache():
    tx, _, _, _ = _pipeline_inputs()
    tx = pd.concat([tx] * 600, ignore_index=True)
    before = prepare_transactions(tx)
    tx.loc[0, "Quantity"] = 17
    after = prepare_transactions(tx)
    assert before.loc[0, "Gross Demand"] == 5
    assert after.loc[0, "Gross Demand"] == 17
    after.loc[0, "Gross Demand"] = 999
    assert prepare_transactions(tx).loc[0, "Gross Demand"] == 17


def test_header_only_months_do_not_reject_valid_history_batch(tmp_path):
    from etl_config import SOURCE_COLUMNS
    from etl_streamlit import run_etl_from_upload
    from test_etl_streamlit import _upload_bytes, _write_baseline
    baseline = tmp_path / "prepared_transactions.csv"
    _write_baseline(baseline)
    empty = pd.DataFrame(columns=SOURCE_COLUMNS).to_csv(index=False).encode()
    result = run_etl_from_upload([(empty, "empty-month.csv"), (_upload_bytes(), "sales.csv")],
                                db_path=tmp_path / "runtime.db", baseline_path=baseline)
    assert result.success, result.error_message
    assert len(result.prepared_transactions) == 2
    assert any("empty-month.csv" in w and "zero transaction rows" in w for w in result.validation_report.warnings)
    bad = run_etl_from_upload([(b"wrong_header\n", "invalid.csv"), (_upload_bytes(), "sales.csv")],
                             db_path=tmp_path / "runtime.db", baseline_path=baseline)
    assert not bad.success
    all_empty = run_etl_from_upload([(empty, "one.csv"), (empty, "two.csv")],
                                   db_path=tmp_path / "runtime.db", baseline_path=baseline)
    assert not all_empty.success
