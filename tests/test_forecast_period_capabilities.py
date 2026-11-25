from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from methodology_config import ForecastConfig
from qa.historical_forecast_evaluation import METHODS, SELECTION, evaluate_series, metrics_for
from qa.monthly_forecast_feasibility import complete_calendar
from qa.prepare_historical_forecast_view import prepare_bundle
from qa.weekly_forecast_feasibility import WeeklyExperimentConfig, paired_results
from utils.forecast_table import sku_forecast_table


def model_history(dates):
    return pd.DataFrame({"Time": dates, "Demand": 2., "Product Key": "fixture",
                         "SKU": "fixture", "Category": "Fixture", "Product": "Fixture"})


def test_monthly_uses_full_boundary_months_and_a_distinct_one_month_target():
    periods = complete_calendar(pd.date_range("2020-05-22", "2026-04-24"))
    assert str(periods[0]) == "2020-06"
    assert str(periods[-1]) == "2026-03"
    with pytest.raises(ValueError, match="gap"):
        complete_calendar(pd.DatetimeIndex(["2024-01-01", "2024-03-31"]))
    history = model_history(pd.date_range("2020-06-01", periods=60, freq="MS"))
    config = ForecastConfig(frequency="M", horizon=1)
    config.validate()
    cutoff = pd.Timestamp("2024-12-31")
    result = evaluate_series(history, cutoff, config)
    assert len(result) == 5
    assert result.forecast_date.eq(pd.Timestamp("2025-01-01")).all()
    assert result.actual.eq(2).all()
    assert result.loc[result.model.isin(METHODS), "prediction"].eq(2).all()
    with pytest.raises(ValueError, match="complete evaluation period"):
        evaluate_series(history, pd.Timestamp("2024-12-15"), config)


def test_weekly_comparison_pairs_identical_sku_and_actual_without_enabling_production_w():
    dates = pd.date_range("2023-01-02", periods=65, freq="W-MON")
    history = model_history(dates)
    cutoff = dates[-2] + pd.Timedelta(days=6)
    targets = pd.DataFrame({
        "product_key": "fixture", "cutoff": cutoff, "cohort": "Fixture",
        "model": list(METHODS), "actual_7d": 2., "predicted_7d": [1., 2., 3.],
        "daily_selected_method": METHODS[0], "daily_ma_window": 3., "daily_es_alpha": np.nan,
    })
    config = WeeklyExperimentConfig()
    config.validate()
    with pytest.raises(ValueError, match="frequency"):
        ForecastConfig(frequency="W", horizon=1).validate()
    result = paired_results(history, targets, config)
    assert result.groupby("frequency").actual.sum().eq(6).all()
    np.testing.assert_allclose(result.loc[result.frequency.eq("Independent weekly"), "prediction"], [2., 2., 2.])
    assert result.loc[result.frequency.eq("Summed daily"), "prediction"].tolist() == [1., 2., 3.]


def test_daily_to_weekly_summary_is_the_sum_of_seven_model_values():
    forecast = pd.DataFrame({"SKU": "fixture", "Method": "Moving Average",
                             "Time": pd.date_range("2026-04-25", periods=7),
                             "Forecast": np.arange(7) / 10})
    before = forecast.copy()
    assert sku_forecast_table({"forecast_output": forecast})["7-Day Projected Units"].iloc[0] == pytest.approx(2.1)
    pd.testing.assert_frame_equal(forecast, before)


def test_raw_mape_is_undefined_for_zero_actual_and_not_zero_accuracy():
    rows = pd.DataFrame({"actual": [0., 2.], "prediction": [1., 1.]})
    mixed, positive = metrics_for(rows), metrics_for(rows.iloc[1:])
    assert mixed["raw_mape_status"] == "Undefined: zero actual" and np.isnan(mixed["raw_mape"])
    assert mixed["adjusted_mape"] == 75
    assert positive["raw_mape"] == 50 and positive["positive_underforecast_rate"] == 100


def test_local_historical_ui_filters_reset_and_never_receive_original_ids(tmp_path: Path):
    dates = pd.date_range("2026-01-05", periods=7).strftime("%Y-%m-%d")
    rows = pd.concat([
        pd.DataFrame({"cohort": "mapped", "cutoff": "2026-01-04", "forecast_date": dates,
                      "model": SELECTION, "actual": units, "prediction": units / 2,
                      "selected_method": "Moving Average", "ma_window": 3, "es_alpha": np.nan,
                      "product_key": key, "analysis_sku": "restricted-code"})
        for key, units in (("original-alpha", 2.), ("original-beta", 4.))
    ], ignore_index=True)
    products = pd.DataFrame({"product_key": ["original-alpha", "original-beta"], "final_category": ["A", "B"]})
    bundle = prepare_bundle(rows, products)
    assert not {"product_key", "analysis_sku"}.intersection(bundle.columns)
    local = tmp_path / "pseudonymized_daily.csv"
    bundle.to_csv(local, index=False)
    assert "original-alpha" not in local.read_text()
    script = f"""
from pathlib import Path
from utils.historical_forecast_view import render_historical_forecast_evaluation
render_historical_forecast_evaluation(Path({str(local)!r}))
"""
    app = AppTest.from_string(script).run()
    app.checkbox(key="hist_eval_show").check().run()
    assert not app.exception
    assert app.metric[0].value == "42.00"
    app.selectbox(key="hist_eval_category").select("B").run()
    app.selectbox(key="hist_eval_product").select("Product 002").run()
    assert not app.exception and app.metric[0].value == "28.00"
    assert app.metric[1].value == "14.00"
    app.button(key="hist_eval_reset").click().run()
    assert app.selectbox(key="hist_eval_category").value == "All categories"
    assert app.selectbox(key="hist_eval_product").value == "All products"
    assert app.metric[0].value == "42.00"
    assert len(app.dataframe[0].value) == 7


def test_defense_presets_use_recorded_sales_and_leave_operational_state_alone(tmp_path: Path):
    earliest = "2024-01-07"
    later = "2024-07-07"
    fixture = pd.concat([
        pd.DataFrame({"cohort": "mapped-480", "cutoff": cutoff, "category": category,
                      "evaluation_product": product,
                      "forecast_date": pd.date_range(cutoff, periods=8)[1:].strftime("%Y-%m-%d"),
                      "model": model, "actual": actual,
                      "prediction": model_prediction, "selected_method": METHODS[0],
                      "ma_window": 3, "es_alpha": .2})
        for cutoff, product, category, actual, prediction in (
            (earliest, "Product 001", "Fixture A", 0, 1),
            (earliest, "Product 002", "Fixture B", 3, 1),
            (earliest, "Product 003", "Fixture A", 3, 3),
            (later, "Product 004", "Fixture B", 10, 10),
        )
        for model, model_prediction in zip(
            (SELECTION, *METHODS), (prediction, prediction, 2 * prediction, 0),
        )
    ], ignore_index=True)
    local = tmp_path / "bundle.csv"
    fixture.to_csv(local, index=False)
    app = AppTest.from_string(f"""
from pathlib import Path
import streamlit as st
from utils.historical_forecast_view import render_historical_forecast_evaluation
st.metric("Operational forecast", st.session_state["forecast_results"]["units"])
render_historical_forecast_evaluation(Path({str(local)!r}))
""")
    app.session_state["forecast_results"] = {"units": 0, "eligible": 480}
    app.run()
    app.checkbox(key="hist_eval_show").check().run()

    app.button(key="hist_eval_example_positive").click().run()
    assert not app.exception
    assert app.selectbox(key="hist_eval_cutoff").value == earliest
    assert app.selectbox(key="hist_eval_category").value == "Fixture B"
    assert app.selectbox(key="hist_eval_product").value == "Product 002"
    assert [metric.value for metric in app.metric] == ["0", "21.00", "7.00"]
    comparison = app.dataframe[1].value.set_index("Model")
    assert comparison["Recorded units"].eq(21).all()
    assert comparison.loc[METHODS[1], "Forecast units"] == 14
    assert comparison.loc[METHODS[2], "Forecast minus actual"] == -21
    wider = app.dataframe[-1].value.copy()

    app.selectbox(key="hist_eval_model").select(METHODS[1]).run()
    assert app.metric[2].value == "14.00"
    assert app.dataframe[0].value["Forecast"].tolist() == [2] * 7
    app.button(key="hist_eval_example_zero").click().run()
    assert app.selectbox(key="hist_eval_category").value == "Fixture A"
    assert app.selectbox(key="hist_eval_product").value == "Product 001"
    assert [metric.value for metric in app.metric] == ["0", "0.00", "7.00"]
    pd.testing.assert_frame_equal(app.dataframe[-1].value, wider)
    app.button(key="hist_eval_reset").click().run()
    assert app.selectbox(key="hist_eval_product").value == "All products"
    assert app.session_state["forecast_results"] == {"units": 0, "eligible": 480}
    assert not app.exception
