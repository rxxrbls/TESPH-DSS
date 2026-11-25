from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from test_downstream_page_rendering import _populated_session
from utils import components, state


PAGES = Path(__file__).resolve().parents[1] / "pages"
CUTOFF = date(2026, 1, 31)
ASSESSMENT = date(2026, 2, 3)


@pytest.fixture
def render(monkeypatch):
    seed = _populated_session()
    transactions = seed["prepared_transactions"]
    seed["prepared_transactions"] = pd.concat([
        transactions.assign(**{
            "Order ID": f"O-{i}", "product_key": f"P-{i}", "SKU Reference No.": f"S-{i}",
            "Product Name": f"Product {i}", "final_base_product_name": f"Product {i}",
            "final_category": category, "order_date": pd.Timestamp(2026, 1, i),
        })
        for i, category in enumerate("ABCD", 1)
    ], ignore_index=True)
    products = pd.DataFrame({
        "SKU": ["S-1", "S-2", "S-3", "S-4"],
        "Product": ["Product 1", "Product 2", "Product 3", "Product 4"],
        "Category": list("ABCD"),
    })
    forecasts = seed["forecast_results"]
    forecasts["category_eligibility"] = products[["Category"]].assign(Selected=[True, True, True, False])
    forecasts["selection_status"] = pd.DataFrame({"History Coverage End": [CUTOFF]})
    forecasts["forecast_output"] = products.merge(
        pd.DataFrame({"Time": pd.date_range("2026-02-01", periods=7)}), how="cross"
    ).assign(Forecast=4.0, Method="Moving Average")
    seed["risk_results"] = products.assign(**{
        "Current Stock": 10, "Forecast Demand": 28.0, "Stock-Out Risk": "Low",
    })
    seed["recommendation_results"] = seed["risk_results"].assign(**{
        "Recommendation": "Maintain stock", "Recommended Quantity": 0,
    })
    seed["mca_results"] = products.assign(**{
        "Priority Rank": [1, 2, 3, 4], "SKU Priority Score": [.9, .8, .7, .6],
        "Priority Level": ["High", "Medium", "Low", "Low"],
    })
    seed["mca_audit"] = products.assign(**{
        "MCA Period Start": date(2026, 1, 1), "MCA Period End": CUTOFF,
    })
    monkeypatch.setattr(components, "guard_protected_page", lambda: None)
    monkeypatch.setattr(state, "ensure_derived_outputs_for_active_dataset", lambda **kwargs: None)
    monkeypatch.setattr(state, "ensure_prescriptive_results_loaded", lambda: "ready")
    monkeypatch.setattr(state, "get_inventory_snapshot_metadata", lambda: {"stock_as_of": ASSESSMENT})
    monkeypatch.setattr(state.st, "page_link", lambda *args, **kwargs: None)

    def run(page):
        app = AppTest.from_file(PAGES / f"{page}.py", default_timeout=30)
        for key, value in seed.items():
            app.session_state[key] = value
        app.run()
        assert not app.exception
        return app

    return run


def button(app, label):
    return next(widget for widget in app.button if widget.label == label)


def page_html(app):
    return " ".join(str(e.value) for e in [*app.markdown, *app.get("html")])


@pytest.mark.parametrize("page", ["dashboard", "sales_product_analytics"])
def test_sales_filters_cover_every_category(render, page):
    app = render(page)
    assert app.multiselect[0].options == list("ABCD")
    assert "Which products are included?" in page_html(app)
    assert "Business Highlights" not in page_html(app)
    if page == "dashboard":
        header, = [element.value for element in app.markdown if '<div class="db-filter-header">' in element.value]
        assert "Filter Results" in header
        assert "January 1, 2026 \u2013 January 4, 2026" in header
        assert page_html(app).count("Sales data coverage:") == 1
    app.multiselect[0].set_value(["D"])
    if page == "sales_product_analytics":
        next(w for w in app.text_input if w.label == "Product / Item Code search").set_value("s-4")
    button(app, "Apply Filters").click().run()
    assert not app.exception
    if page == "dashboard":
        assert header in page_html(app)
    state_key = "dashboard_display_filters" if page == "dashboard" else "sales_display_filters"
    assert app.session_state[state_key][1] == ["D"]
    button(app, "Reset").click().run()
    assert not app.exception
    assert app.session_state[state_key][1] == []


@pytest.mark.parametrize("page, supported_date", [
    ("demand_forecast", CUTOFF),
    ("stock_out_risk", ASSESSMENT),
    ("replenishment_recommendations", ASSESSMENT),
])
def test_saved_outputs_use_approved_scope_and_dates(render, page, supported_date):
    app = render(page)
    assert next(w for w in app.selectbox if w.label == "Category").options == [
        "All Categories", "A", "B", "C",
    ]
    assert "Eligible categories: A, B, C." in page_html(app)
    assert "Product 4" not in page_html(app)
    assert "Review Before Ordering" not in page_html(app)
    assert app.date_input[0].value == supported_date
    app.date_input[0].set_value(date(2026, 1, 1))
    button(app, "Apply Filters").click().run()
    assert not app.exception
    assert any("Saved results are available only" in message.value for message in app.info)
    button(app, "Reset").click().run()
    assert not app.exception
    assert app.date_input[0].value == supported_date


def test_priority_search_keeps_rank_and_restricts_detail(render):
    app = render("product_prioritization")
    assert "Eligible categories: A, B, C." in page_html(app)
    assert "Review Before Ordering" not in page_html(app)
    next(w for w in app.text_input if w.label == "Product / Item Code search").set_value("s-2")
    button(app, "Apply Filters").click().run()
    assert not app.exception
    assert 'class="pf-rank">2<' in page_html(app)
    detail = next(w for w in app.selectbox if w.label == "Select Product")
    assert detail.options == ["All matching products", "Product 2 / B / Item Code: S-2"]
    assert "Overall Priority Rating" in page_html(app)
    button(app, "Reset").click().run()
    assert len(next(w for w in app.selectbox if w.label == "Select Product").options) == 4


def test_filter_panel_avoids_widget_state_duplication_warning(render, monkeypatch, caplog):
    from streamlit.elements.lib import policies

    monkeypatch.setattr(policies.runtime, "exists", lambda: True)
    for page, state_key in (
        ("dashboard", "dashboard_display_filters"),
        ("sales_product_analytics", "sales_display_filters"),
    ):
        monkeypatch.setattr(policies, "_shown_default_value_warning", False)
        with caplog.at_level("WARNING", logger=policies._LOGGER.name):
            caplog.clear()
            app = render(page)
            assert app.date_input[0].value == (date(2026, 1, 1), date(2026, 1, 4))
            app.date_input[0].set_value((date(2026, 1, 2), date(2026, 1, 3)))
            button(app, "Apply Filters").click().run()
            assert not app.exception
            assert app.session_state[state_key][0] == (date(2026, 1, 2), date(2026, 1, 3))
            app.date_input[0].set_value((date(2026, 1, 2),))
            button(app, "Apply Filters").click().run()
            assert not app.exception
            assert any("Select both dates" in w.value for w in app.warning)
            button(app, "Reset").click().run()
            assert not app.exception
            assert app.date_input[0].value == (date(2026, 1, 1), date(2026, 1, 4))
        duplication_warnings = [
            rec.getMessage()
            for rec in caplog.records
            if "created with a default value" in rec.getMessage()
        ]
        assert duplication_warnings == [], f"{page} logged widget duplication warning: {duplication_warnings}"
