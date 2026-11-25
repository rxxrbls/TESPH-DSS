from pathlib import Path

import pandas as pd
import pytest

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

import utils.analytics_display as analytics_display
import utils.state as shared_state
from utils.state import DEFAULT_STATE, DataStatus


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _html(app):
    return "\n".join(str(item.value) for item in [*app.markdown, *app.get("html")])


def _button(app, label):
    return next(widget for widget in app.button if widget.label == label)


def _populated_session() -> dict:
    dataset_id = "ui-test-dataset"
    return {
        **DEFAULT_STATE,
        "authenticated": True,
        "data_status": DataStatus.DATA_READY.value,
        "prepared_transactions": pd.DataFrame([{
            "Order ID": "O-1",
            "Order Status": "Completed",
            "SKU Reference No.": "S-1",
            "Product Name": "Product 1",
            "product_key": "P-1",
            "final_base_product_name": "Product 1",
            "final_category": "A",
            "order_date": pd.Timestamp("2026-01-01"),
            "Quantity": 5,
            "Returned quantity": 0,
            "Deal Price": 20.0,
            "Total Buyer Payment": 100.0,
            "is_completed": True,
            "is_cancelled": False,
            "is_returned": False,
        }]),
        "active_dataset_id": dataset_id,
        "_runtime_authority_loaded": True,
        "_bootstrapped": True,
        "star_schema": {"dim_product": pd.DataFrame({"product_key": ["P-1"]})},
        "analytics_results": {
            "sales_summary": pd.DataFrame([{
                "Gross Revenue": 100.0,
                "Net Revenue After Returns": 90.0,
                "Gross Demand": 5,
                "Return Quantity Rate": 0.2,
                "Cancellation Order Rate": 0.0,
                "Order Count": 2,
                "Product Count": 1,
                "Average Order Value": 50.0,
                "Returned Quantity": 1,
                "Return Order Rate": 0.5,
            }]),
            "sales_trends": pd.DataFrame([{
                "Time": pd.Timestamp("2026-01-01"),
                "Category": "A",
                "Net Revenue After Returns": 90.0,
                "Gross Demand": 5,
            }]),
            "product_performance": pd.DataFrame([{
                "Product Key": "P-1",
                "SKU": "S-1",
                "Product": "Product 1",
                "Category": "A",
                "Gross Revenue": 100.0,
                "Net Inventory Demand": 5,
                "Returned Quantity": 1,
                "Return Quantity Rate": 0.2,
            }]),
            "return_indicators": pd.DataFrame([{
                "Returned Quantity": 1,
                "Return Order Rate": 0.5,
            }]),
            "return_indicators_by_category": pd.DataFrame([{
                "Category": "A",
                "Returned Quantity": 1,
            }]),
            "order_status": pd.DataFrame([{
                "Order Status": "Cancelled",
                "Order Count": 1,
                "Quantity": 1,
            }]),
            "movement_classified": pd.DataFrame([{
                "Product": "Product 1",
                "Movement Classification": "Stable",
            }]),
            "sales_velocity": pd.DataFrame([{"SKU": "S-1", "Velocity": 1.0}]),
        },
        "analytics_dataset_id": dataset_id,
        "forecast_results": {
            "category_eligibility": pd.DataFrame([{
                "Category": "A",
                "Eligible": True,
                "Eligibility Rank": 1,
                "Selected": True,
                "Demand Contribution": 1.0,
                "Revenue Contribution": 1.0,
                "Contribution": 1.0,
            }]),
            "category_validation_detail": pd.DataFrame([
                {
                    "Category": "A",
                    "Time": pd.Timestamp("2026-01-01"),
                    "Method": "Moving Average",
                    "Actual": 5.0,
                    "Forecast": 4.0,
                },
                {
                    "Category": "A",
                    "Time": pd.Timestamp("2026-01-02"),
                    "Method": "Moving Average",
                    "Actual": 6.0,
                    "Forecast": 5.0,
                },
            ]),
            "selection_status": pd.DataFrame([{
                "Status": "Ready",
                "Forecast SKU Count": 1,
                "History Coverage End": pd.Timestamp("2026-01-31"),
            }]),
            "forecast_output": pd.DataFrame([
                {"SKU": "S-1", "Product": "Product 1", "Category": "A",
                 "Time": pd.Timestamp("2026-02-01") + pd.Timedelta(days=day),
                 "Forecast": 4.0 if day == 0 else 0.0, "Method": "Moving Average"}
                for day in range(7)
            ]),
            "product_forecast": pd.DataFrame([{
                "Product": "Product 1",
                "Category": "A",
                "Time": pd.Timestamp("2026-02-01"),
                "Forecast": 4.0,
            }]),
            "category_forecast": pd.DataFrame([{
                "Category": "A",
                "Time": pd.Timestamp("2026-02-01"),
                "Forecast": 4.0,
            }]),
            "validation_metrics": pd.DataFrame([{
                "SKU": "S-1",
                "Category": "A",
                "Method": "Moving Average",
                "MAE": 1.0,
                "RMSE": 1.0,
                "MAPE": 10.0,
                "R2": 0.9,
            }]),
            "best_methods": pd.DataFrame([{
                "SKU": "S-1",
                "Category": "A",
                "Method": "Moving Average",
            }]),
            "parameter_search": pd.DataFrame([{"SKU": "S-1", "Method": "MA"}]),
            "eligibility": pd.DataFrame([{"SKU": "S-1", "Eligible": True}]),
        },
        "forecast_dataset_id": dataset_id,
        "inventory_data": pd.DataFrame([{"SKU": "S-1", "Stock": 10}]),
        "inventory_crosswalk": pd.DataFrame([{
            "product_key": "P-1",
            "SKU": "S-1",
            "Stock": 10,
            "match_status": "candidate",
            "mapping_review_required": False,
        }]),
        "inventory_validation": {"valid": True, "stock_as_of": pd.Timestamp("2026-01-31")},
        "risk_results": pd.DataFrame([{
            "SKU": "S-1",
            "Product": "Product 1",
            "Category": "A",
            "Current Stock": 10,
            "Forecast Demand": 4.0,
            "Stock-Out Risk": "Low",
        }]),
        "mca_results": pd.DataFrame([{"SKU": "S-1", "Priority Rank": 1, "SKU Priority Score": 0.8, "Priority Level": "High"}]),
        "recommendation_results": pd.DataFrame([{
            "SKU": "S-1",
            "Product": "Product 1",
            "Category": "A",
            "Recommended Quantity": 2,
        }]),
        "prescriptive_dataset_id": dataset_id,
    }


def test_authenticated_router_renders_populated_downstream_page_inputs(monkeypatch):
    charts = []
    monkeypatch.setattr(
        analytics_display.st,
        "vega_lite_chart",
        lambda frame, spec, **_kwargs: charts.append((frame.copy(), spec)),
    )
    app = AppTest.from_file(APP_PATH, default_timeout=30)
    for key, value in _populated_session().items():
        app.session_state[key] = value

    app.run()
    dashboard_kpis = " ".join(
        str(element.value) for element in app.markdown
        if 'class="db-kpi"' in str(element.value)
    )
    assert not app.exception
    assert "₱100.00" in dashboard_kpis
    assert len(charts) == 3
    category_mix_spec = charts[1][1]
    assert category_mix_spec["mark"]["type"] == "arc"
    assert category_mix_spec["mark"]["innerRadius"] > 0

    def assert_charts_are_bound_to_dataframes(start: int, expected: int) -> None:
        new_charts = charts[start:]
        assert len(new_charts) == expected
        for frame, spec in new_charts:
            encoding = spec["encoding"]
            fields = {
                encoding[channel]["field"]
                for channel in ("x", "y", "theta", "color")
                if channel in encoding
            } | {
                tooltip["field"] for tooltip in encoding.get("tooltip", [])
            }
            mark = spec["mark"]
            assert not frame.empty
            assert fields.issubset(frame.columns)
            assert spec.get("height", 0) > 0
            assert mark.get("opacity", 1) > 0

    assert_charts_are_bound_to_dataframes(0, 3)

    expected_pages = {
        "sales_product_analytics": ("Product Performance", 2),
        "demand_forecast": ("Product Forecast", None),
        "stock_out_risk": ("Product Risk Overview", 0),
        "product_prioritization": ('class="pf-score">0.800<', 0),
        "replenishment_recommendations": ("Stock is Enough", 0),
    }
    for page, (marker, expected_charts) in expected_pages.items():
        previous_chart_count = len(charts)
        app.switch_page(f"pages/{page}.py").run()
        assert not app.exception, page
        assert marker in _html(app), page
        assert "Product 1" in _html(app), page
        assert app.session_state["active_dataset_id"] == app.session_state["analytics_dataset_id"]
        assert app.session_state["active_dataset_id"] == app.session_state["forecast_dataset_id"]
        if expected_charts is not None:
            assert_charts_are_bound_to_dataframes(previous_chart_count, expected_charts)
    app.switch_page("pages/demand_forecast.py").run()
    assert any(b.label == "Download forecast eligibility" for b in app.get("download_button"))
    assert any(table.value["SKU"].tolist() == ["S-1"] for table in app.dataframe)


def test_filters_update_page_outputs_and_keep_original_rank(monkeypatch):
    from datetime import date

    session = _populated_session()
    tx = session["prepared_transactions"]
    second = tx.iloc[0].to_dict()
    second.update({"Order ID": "O-2", "Order Status": "Cancelled", "SKU Reference No.": "S-2",
                   "Product Name": "Product 2", "final_base_product_name": "Product 2",
                   "product_key": "P-2", "final_category": "B", "order_date": pd.Timestamp("2026-01-02"),
                   "is_completed": False, "is_cancelled": True})
    session["prepared_transactions"] = pd.concat([tx, pd.DataFrame([second])], ignore_index=True)
    session["forecast_results"]["eligibility"] = pd.DataFrame([
        {"Product Key": "P-1", "SKU": "S-1", "Category": "A", "Eligible": True, "Reason": "Eligible"},
        {"Product Key": "P-2", "SKU": "S-2", "Category": "B", "Eligible": False, "Reason": "Missing mapping"},
    ])
    session["risk_results"] = pd.DataFrame([
        {"SKU": "S-1", "Product": "Product 1", "Category": "A", "Current Stock": 10,
         "Forecast Demand": 4, "Stock-Out Risk": "Low"},
        {"SKU": "S-2", "Product": "Product 2", "Category": "B", "Current Stock": 0,
         "Forecast Demand": 2, "Stock-Out Risk": "High"},
    ])
    session["recommendation_results"] = session["risk_results"].assign(
        Recommendation=["Maintain stock", "Replenish to target"], **{"Recommended Quantity": [0, 2]}
    )
    rankings = session["risk_results"][["SKU", "Product", "Category"]].assign(
        **{"Priority Rank": [1, 7], "SKU Priority Score": [.8, .4], "Priority Level": ["High", "Low"]}
    )
    session["mca_results"] = rankings

    session["forecast_results"]["category_eligibility"] = pd.DataFrame(
        {"Category": ["A", "B"], "Selected": [True, True]}
    )
    app = AppTest.from_file(APP_PATH, default_timeout=30)
    for key, value in session.items():
        app.session_state[key] = value

    def apply():
        _button(app, "Apply Filters").click().run()
        assert not app.exception

    def reset():
        _button(app, "Reset").click().run()
        assert not app.exception

    app.run()
    app.date_input(key="dashboard_display_filters_0").set_value((date(2026, 1, 2), date(2026, 1, 2)))
    app.multiselect(key="dashboard_display_filters_1").set_value(["A"])
    apply()
    assert any("No transactions match these filters" in item.value for item in app.info)
    reset()
    assert 'class="db-kpi"' in _html(app)

    app.switch_page("pages/sales_product_analytics.py").run()
    app.selectbox(key="sales_display_filters_3").select("Zero Sales")
    apply()
    assert "Product 2" in _html(app) and "Product 1" not in _html(app)
    reset()
    assert "Product 1" in _html(app)

    app.switch_page("pages/demand_forecast.py").run()
    original_forecast = session["forecast_results"]["forecast_output"].copy()
    app.selectbox(key="forecast_eligibility_filter").select("Excluded").run()
    assert not app.exception
    audit = next(table.value for table in app.dataframe if "Eligible" in table.value)
    assert audit["SKU"].tolist() == ["S-2"]
    assert any("Excluded products are listed" in node.value for node in app.caption)
    app.selectbox(key="forecast_eligibility_filter").select("All").run()
    audit = next(table.value for table in app.dataframe if "Eligible" in table.value)
    assert audit["SKU"].tolist() == ["S-1", "S-2"]
    pd.testing.assert_frame_equal(app.session_state["forecast_results"]["forecast_output"], original_forecast)

    app.switch_page("pages/stock_out_risk.py").run()
    app.text_input(key="ir_display_filters_2").set_value("S-1")
    app.selectbox(key="ir_display_filters_3").select("High")
    apply()
    assert "Showing 0 of 2 products" in _html(app)
    reset()
    assert "Showing 2 of 2 products" in _html(app)

    app.switch_page("pages/replenishment_recommendations.py").run()
    app.selectbox(key="rr_display_filters_2").select("Restock Soon")
    apply()
    assert "<strong>Stock is Enough</strong><b>0</b>" in _html(app)
    reset()
    assert "<strong>Stock is Enough</strong><b>1</b>" in _html(app)

    app.switch_page("pages/product_prioritization.py").run()
    app.selectbox(key="pf_display_filters_3").select("B")
    app.selectbox(key="pf_display_filters_1").select("Low")
    apply()
    assert "<strong>Products Reviewed</strong><b>1</b>" in _html(app)
    assert 'class="pf-rank">7<' in _html(app) and 'class="pf-score">0.400<' in _html(app)
    assert app.selectbox(key="pf_selected_product").value == "S-2"
    assert any(b.label == "Download MCA rankings" for b in app.get("download_button"))
    pd.testing.assert_frame_equal(app.session_state["mca_results"], rankings)
    reset()
    assert "<strong>Products Reviewed</strong><b>2</b>" in _html(app)


def test_demand_forecast_page_auto_generates_missing_forecast(monkeypatch):
    generation_calls = []

    def fake_ensure_outputs():
        generation_calls.append(True)
        shared_state.st.session_state["forecast_results"] = {
            "category_eligibility": pd.DataFrame([
                {
                    "Category": "Kitchenware",
                    "Eligible": True,
                    "Eligibility Rank": 1,
                    "Selected": True,
                    "Demand Contribution": 0.4,
                    "Revenue Contribution": 0.3,
                    "Contribution": 0.35,
                }
            ]),
            "sku_dataset": pd.DataFrame([
                {
                    "SKU": "S-1",
                    "Product": "Product 1",
                    "Category": "Kitchenware",
                    "Time": pd.Timestamp("2026-04-01"),
                    "Demand": 10,
                    "Revenue": 100,
                    "Observed": True,
                }
            ]),
            "category_validation_detail": pd.DataFrame([
                {
                    "Category": "Kitchenware",
                    "Time": pd.Timestamp("2026-04-02"),
                    "Method": "Moving Average",
                    "Actual": 10,
                    "Forecast": 9,
                },
                {
                    "Category": "Kitchenware",
                    "Time": pd.Timestamp("2026-04-02"),
                    "Method": "Exponential Smoothing",
                    "Actual": 10,
                    "Forecast": 8,
                },
                {
                    "Category": "Kitchenware",
                    "Time": pd.Timestamp("2026-04-02"),
                    "Method": "Linear Regression",
                    "Actual": 10,
                    "Forecast": 11,
                },
            ]),
            "forecast_output": pd.DataFrame(columns=[
                "SKU",
                "Product",
                "Category",
                "Time",
                "Forecast",
                "Method",
            ]),
            "validation_metrics": pd.DataFrame([
                {
                    "SKU": "S-1",
                    "Product": "Product 1",
                    "Category": "Kitchenware",
                    "Method": "Moving Average",
                    "MAE": 1,
                    "RMSE": 1,
                    "MAPE": 10,
                    "R2": 0.9,
                    "MAPE Status": "Defined",
                }
            ]),
            "best_methods": pd.DataFrame([
                {
                    "SKU": "S-1",
                    "Method": "Moving Average",
                }
            ]),
            "selection_status": pd.DataFrame([{
                "Status": "Ready",
                "Forecast SKU Count": 1,
            }]),
        }
        shared_state.st.session_state["forecast_dataset_id"] = shared_state.st.session_state["active_dataset_id"]

    monkeypatch.setattr(shared_state, "ensure_derived_outputs_for_active_dataset", fake_ensure_outputs)
    forecast_page = APP_PATH.parent / "pages" / "demand_forecast.py"
    app = AppTest.from_file(str(forecast_page), default_timeout=30)
    app.session_state["authenticated"] = True
    app.session_state["data_status"] = DataStatus.DATA_READY.value
    app.session_state["prepared_transactions"] = pd.DataFrame({"Order ID": ["O-1"]})
    app.session_state["active_dataset_id"] = "ui-test-dataset"
    app.session_state["_runtime_authority_loaded"] = True
    app.run()

    assert not app.exception
    assert generation_calls == [True]
    assert all(button.label != "Prepare demand forecast" for button in app.button)
    assert not any(
        "Forecast chart data is unavailable" in str(element.value)
        for element in app.markdown
    )

    app.run()
    assert not app.exception
    assert generation_calls == [True]


def test_zero_demand_forecast_and_no_demand_risk_messages_render(monkeypatch):
    monkeypatch.setattr(shared_state, "ensure_derived_outputs_for_active_dataset", lambda *args, **kwargs: None)
    monkeypatch.setattr(shared_state, "has_valid_forecast_for_active_dataset", lambda: True)

    app = AppTest.from_file(str(APP_PATH.parent / "pages" / "demand_forecast.py"), default_timeout=30)
    for key, value in {
        "authenticated": True,
        "data_status": DataStatus.DATA_READY.value,
        "prepared_transactions": pd.DataFrame({"Order ID": ["O-1"]}),
        "active_dataset_id": "ui-test-dataset",
        "prescriptive_dataset_id": "ui-test-dataset",
        "_runtime_authority_loaded": True,
        "_bootstrapped": True,
        "forecast_results": {
            "category_eligibility": pd.DataFrame([{
                "Category": "A",
                "Eligible": True,
                "Eligibility Rank": 1,
                "Selected": True,
                "Demand Contribution": 0.0,
                "Revenue Contribution": 0.0,
                "Contribution": 0.0,
            }]),
            "forecast_output": pd.DataFrame([
                {
                    "SKU": "S-1",
                    "Product": "Product 1",
                    "Category": "A",
                    "Time": pd.Timestamp("2026-04-01") + pd.Timedelta(days=day),
                    "Forecast": 0.0,
                    "Method": "Moving Average",
                }
                for day in range(7)
            ]),
            "validation_metrics": pd.DataFrame([{
                "SKU": "S-1",
                "Category": "A",
                "Method": "Moving Average",
                "MAE": 0.0,
                "RMSE": 0.0,
                "MAPE": 0.0,
                "R2": 0.0,
            }]),
            "best_methods": pd.DataFrame([{
                "SKU": "S-1",
                "Category": "A",
                "Method": "Moving Average",
            }]),
            "selection_status": pd.DataFrame([{
                "Status": "Ready",
                "Forecast SKU Count": 1,
                "History Coverage End": pd.Timestamp("2026-03-31"),
            }]),
        },
        "risk_results": pd.DataFrame([{
            "SKU": "S-1",
            "Product": "Product 1",
            "Category": "A",
            "Current Stock": 10,
            "Forecast Demand": 0.0,
            "Stock-Out Risk": "No Forecast Demand",
        }]),
        "mca_results": pd.DataFrame(),
        "recommendation_results": pd.DataFrame(),
    }.items():
        app.session_state[key] = value
    app.run()
    assert not app.exception
    texts = "\n".join(str(element.value) for element in [*app.markdown, *app.caption])
    assert "no-demand result" in texts.lower()

    monkeypatch.setattr(st, "page_link", lambda *a, **kw: None)  # Router link is covered through app.py.
    risk_app = AppTest.from_file(str(APP_PATH.parent / "pages" / "stock_out_risk.py"), default_timeout=30)
    for key, value in {
        "authenticated": True,
        "data_status": DataStatus.DATA_READY.value,
        "prepared_transactions": pd.DataFrame({"Order ID": ["O-1"]}),
        "active_dataset_id": "ui-test-dataset",
        "prescriptive_dataset_id": "ui-test-dataset",
        "_runtime_authority_loaded": True,
        "_bootstrapped": True,
        "risk_results": pd.DataFrame([{
            "SKU": "S-1",
            "Product": "Product 1",
            "Category": "A",
            "Current Stock": 10,
            "Forecast Demand": 0.0,
            "Stock-Out Risk": "No Forecast Demand",
        }]),
        "mca_results": pd.DataFrame([{
            "SKU": "S-1",
            "Priority Level": "Low",
        }]),
        "forecast_results": _populated_session()["forecast_results"],
        "forecast_dataset_id": "ui-test-dataset",
        "inventory_validation": {"valid": True, "stock_as_of": pd.Timestamp("2026-01-31")},
    }.items():
        risk_app.session_state[key] = value
    risk_app.run()
    assert not risk_app.exception
    risk_html = " ".join(m.value for m in risk_app.markdown)
    assert "No Forecast Demand" in risk_html
    assert any(b.label == "Download full product details" for b in risk_app.get("download_button"))


def test_risk_page_exposes_critical_and_unavailable_evidence_states(monkeypatch):
    """Every backend classification must be visible and filterable in the risk UI."""
    monkeypatch.setattr(
        shared_state,
        "ensure_derived_outputs_for_active_dataset",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(st, "page_link", lambda *a, **kw: None)  # Router link is covered through app.py.
    risk_app = AppTest.from_file(
        str(APP_PATH.parent / "pages" / "stock_out_risk.py"),
        default_timeout=30,
    )
    for key, value in {
        "authenticated": True,
        "data_status": DataStatus.DATA_READY.value,
        "prepared_transactions": pd.DataFrame({"Order ID": ["O-1"]}),
        "active_dataset_id": "ui-test-dataset",
        "prescriptive_dataset_id": "ui-test-dataset",
        "_runtime_authority_loaded": True,
        "_bootstrapped": True,
        "risk_results": pd.DataFrame([
            {
                "SKU": "S-critical",
                "Product": "Critical product",
                "Category": "A",
                "Current Stock": 0,
                "Forecast Demand": 5.0,
                "Stock-Out Risk": "Critical",
            },
            {
                "SKU": "S-missing",
                "Product": "Missing stock evidence",
                "Category": "A",
                "Current Stock": None,
                "Forecast Demand": 5.0,
                "Stock-Out Risk": "Insufficient Stock Data",
            },
        ]),
        "mca_results": pd.DataFrame([
            {"SKU": "S-critical", "Priority Level": "High"},
            {"SKU": "S-missing", "Priority Level": "Low"},
        ]),
        "recommendation_results": pd.DataFrame(),
        "forecast_results": _populated_session()["forecast_results"],
        "forecast_dataset_id": "ui-test-dataset",
        "inventory_validation": {"valid": True, "stock_as_of": pd.Timestamp("2026-01-31")},
    }.items():
        risk_app.session_state[key] = value

    risk_app.run()

    assert not risk_app.exception
    risk_html = " ".join(m.value for m in risk_app.markdown)
    assert "Critical product" in risk_html and "Stock Data Unavailable" in risk_html
    risk_app.selectbox(key="ir_display_filters_3").select("Critical")
    _button(risk_app, "Apply Filters").click().run()
    filtered_html = " ".join(m.value for m in risk_app.markdown)
    assert "Critical product" in filtered_html
    assert "Missing stock evidence" not in filtered_html


def test_restock_page_marks_provisional_output_before_export(monkeypatch):
    """A review-required status must be visible on-page, not only in CSV data."""
    monkeypatch.setattr(
        shared_state,
        "ensure_derived_outputs_for_active_dataset",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        shared_state,
        "ensure_prescriptive_results_loaded",
        lambda: "ready",
    )
    app = AppTest.from_file(
        str(APP_PATH.parent / "pages" / "replenishment_recommendations.py"),
        default_timeout=30,
    )
    recommendations = pd.DataFrame([
        {
            "SKU": "S-1",
            "Product": "Product 1",
            "Category": "A",
            "Current Stock": 1,
            "Forecast Demand": 7.0,
            "Stock-Out Risk": "Critical",
            "Recommendation Priority": "Immediate",
            "Recommendation": "Replenish to target",
            "Recommended Quantity": 10,
        }
    ])
    recommendations.attrs["provisional"] = True
    for key, value in {
        "authenticated": True,
        "data_status": DataStatus.DATA_READY.value,
        "prepared_transactions": pd.DataFrame({"Order ID": ["O-1"]}),
        "active_dataset_id": "ui-test-dataset",
        "_runtime_authority_loaded": True,
        "_bootstrapped": True,
        "recommendation_results": recommendations,
        "forecast_results": _populated_session()["forecast_results"],
        "forecast_dataset_id": "ui-test-dataset",
        "inventory_validation": {"valid": False},
    }.items():
        app.session_state[key] = value

    monkeypatch.setattr("utils.inventory_audit_view.input_dates", lambda _: {
        "Stock Snapshot Date": "2026-09-09", "Forecast Start": "2026-04-25", "Forecast End": "2026-05-01"})
    app.run()

    assert not app.exception
    assert any("later than the forecast period" in item.value for item in app.warning)
    assert "SKU: S-1" in " ".join(item.value for item in app.markdown)
    assert any(
        "Preliminary" in element.value and "review before ordering" in element.value.casefold()
        for element in app.warning
    )
    assert any(
        button.label == "Export Restock Plan"
        for button in app.get("download_button")
    )
