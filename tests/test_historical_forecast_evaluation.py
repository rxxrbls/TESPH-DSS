import numpy as np
import pandas as pd
import pytest

from methodology_config import ForecastConfig
from qa.historical_forecast_evaluation import (
    BENCHMARK, SELECTION, choose_cutoffs, evaluate_series, summarize,
)


def test_cutoff_rule_skips_incomplete_target_week_and_uses_first_subsequent_sunday():
    days = pd.date_range("2026-01-01", "2026-01-31").difference(
        pd.DatetimeIndex(["2026-01-06"])
    )
    assert choose_cutoffs(days, 1) == [pd.Timestamp("2026-01-11")]


def test_outer_actuals_do_not_affect_tuning_forecast_or_method_choice():
    calendar = pd.date_range("2026-01-01", periods=70)
    history = pd.DataFrame({
        "Time": calendar, "Demand": np.where(np.arange(70) % 3 == 0, 2., 0.),
        "Category": "Fixture category", "Product": "Fixture product", "SKU": "fixture",
    })
    cutoff = calendar[-8]
    config = ForecastConfig()
    baseline = evaluate_series(history, cutoff, config)
    changed = history.copy()
    changed.loc[changed.Time.gt(cutoff), "Demand"] = 75
    comparison = evaluate_series(changed, cutoff, config)
    assert len(baseline) == 35
    assert baseline.actual.ne(comparison.actual).all()
    pd.testing.assert_frame_equal(baseline.drop(columns="actual"), comparison.drop(columns="actual"))
    assert baseline.loc[baseline.model.eq(BENCHMARK), "prediction"].eq(0).all()
    selected = baseline.loc[baseline.model.eq(SELECTION)]
    winner = baseline.loc[baseline.model.eq(selected.selected_method.iloc[0])]
    np.testing.assert_array_equal(selected.prediction, winner.prediction)


def test_an_outer_calendar_gap_is_rejected():
    dates = pd.date_range("2026-01-01", periods=70)
    history = pd.DataFrame({"Time": dates, "Demand": 1., "Category": "Fixture",
                            "SKU": "fixture", "Product": "Fixture"})
    with pytest.raises(ValueError, match="Outer targets"):
        evaluate_series(history.drop(index=67), dates[-8], ForecastConfig())


def test_metrics_keep_zero_actual_rows_and_report_positive_segment_separately():
    frame = pd.DataFrame({"cohort": "fixture", "model": BENCHMARK,
                          "actual": [0., 2., 0.], "prediction": [0., 0., 3.]})
    result = summarize(frame).set_index("actual_segment")
    assert result.observations.to_dict() == {"all": 3, "positive": 1, "zero": 2}
    assert result.loc["positive", "adjusted_mape"] == 100
    assert result.loc["zero", "adjusted_mape"] == 150
    assert result.loc["all", "underforecast"] == result.loc["all", "overforecast"] == 1
