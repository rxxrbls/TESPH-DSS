"""UI contracts using synthetic data, never live approval claims."""

from dataclasses import asdict
from pathlib import Path

import pytest

st = pytest.importorskip("streamlit")
import pandas as pd
from streamlit.testing.v1 import AppTest

from test_week2 import approved_mapping, settings, transactions


def eligible_forecast_transactions():
    """Provide the 24 complete months required by the approved Top 3 rule."""
    data = transactions()
    history = []
    for sku, quantity in (("001", 1), ("002", 2)):
        template = data.loc[data["SKU Reference No."].eq(sku)].iloc[0].copy()
        for day in pd.date_range("2024-01-01", periods=24, freq="MS"):
            row = template.copy()
            row["Order ID"] = f"{sku}-monthly-{day:%Y-%m}"
            row["order_date"] = day
            row["Quantity"] = quantity
            row["Total Buyer Payment"] = quantity * 10
            history.append(row)
    return pd.concat([data, pd.DataFrame(history)], ignore_index=True)


@pytest.fixture
def app(monkeypatch):
    data = transactions()
    monkeypatch.setattr("analytics_data.load_transactions", lambda: data.copy())
    st.cache_data.clear()
    result = AppTest.from_file(Path(__file__).resolve().parents[1] / "analytics_app.py", default_timeout=30).run()
    yield result
    st.cache_data.clear()


@pytest.fixture
def forecast_app(monkeypatch):
    data = eligible_forecast_transactions()
    monkeypatch.setattr("analytics_data.load_transactions", lambda: data.copy())
    st.cache_data.clear()
    result = AppTest.from_file(Path(__file__).resolve().parents[1] / "analytics_app.py", default_timeout=30).run()
    yield result
    st.cache_data.clear()


def assert_healthy(app):
    assert not app.exception
    assert not app.error


def test_descriptive_views_and_filters(app):
    assert_healthy(app)
    assert len(app.tabs) == 6
    assert app.metric[0].value == "PHP 1,200.00"
    app.text_input(key="product_search").set_value("does-not-exist").run()
    assert_healthy(app)
    assert any("No matching records" in i.value for i in app.info)


def test_forecast_without_mapping_is_explicit(app):
    app.radio[0].set_value("Demand Forecast").run()
    assert_healthy(app)
    assert any("Operational forecasts are withheld" in i.value for i in app.info)


def test_forecast_shows_selected_method_metrics_and_sku_choice(forecast_app):
    forecast_app.session_state["sku_mapping"] = approved_mapping(eligible_forecast_transactions())
    forecast_app.session_state["forecast_config"] = asdict(settings(validation_periods=5))
    forecast_app.radio[0].set_value("Demand Forecast").run()
    assert_healthy(forecast_app)
    assert [m.label for m in forecast_app.metric] == ["MAE", "RMSE", "Adjusted MAPE", "R2"]
    assert forecast_app.metric[2].value != "N/A"
    assert len(forecast_app.tabs) == 5
    forecast_app.selectbox[0].set_value("002").run()
    assert_healthy(forecast_app)
    assert any(s.value.startswith("Selected Method:") for s in forecast_app.subheader)


def test_multi_step_chart_has_explicit_origin(forecast_app):
    forecast_app.session_state["sku_mapping"] = approved_mapping(eligible_forecast_transactions())
    forecast_app.session_state["forecast_config"] = asdict(settings(horizon=2))
    forecast_app.radio[0].set_value("Demand Forecast").run()
    assert_healthy(forecast_app)
    assert forecast_app.selectbox[1].label == "Validation origin"
    forecast_app.selectbox[1].select_index(1).run()
    assert_healthy(forecast_app)
