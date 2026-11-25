import pandas as pd
from utils import analytics_display as display


def test_product_chart_preserves_distinct_variations_and_raw_values(monkeypatch):
    products = pd.DataFrame({"Product":["Cover", "Cover", "Toy"], "Product Key":["a", "b", "c"],
                             "SKU":[None, None, "toy"], "Category":["Kitchen", "Kitchen", "Toys"],
                             "Gross Revenue":[200., 100., 50.], "Net Inventory Demand":[20, 10, 5]})
    source = pd.DataFrame({"product_key":["a", "b", "c"], "Variation Name":["5 layer", "4 layer", "Blue"]})
    original = products.copy(deep=True)
    rendered = []
    monkeypatch.setattr(display.st, "vega_lite_chart", lambda frame, spec, **kwargs: rendered.append((frame,spec)))
    assert display.render_product_performance(products, transactions=source)
    frame, spec = rendered[0]
    assert frame["Product / Variation"].nunique() == 3
    assert frame["Gross Revenue"].tolist() == [200.,100.,50.]
    assert spec["encoding"]["y"]["field"] == "Product / Variation"
    assert frame["Item Code"].tolist() == ["Item code unavailable", "Item code unavailable", "toy"]
    pd.testing.assert_frame_equal(products, original)


def test_missing_variation_labels_cannot_merge_distinct_chart_bars():
    products=pd.DataFrame({"Product":["Cover","Cover"],"Gross Revenue":[200,100]})
    result=display.product_chart_rows(products)
    assert result["Product / Variation"].is_unique
    assert result["Gross Revenue"].sum()==300


def test_zero_restock_never_inherits_mca_urgency_and_uses_rank_order(monkeypatch):
    rows = pd.DataFrame({"Product":["Same name", "Same name"], "SKU":["low-sku", "high-sku"],
                         "Recommended Quantity":[0,0], "Recommendation Priority":["None","None"],
                         "Priority Level":["Low","High"], "Priority Rank":[14,1]})
    html=[]
    monkeypatch.setattr(display.st,"markdown",lambda value,**kwargs:html.append(value))
    assert display.render_priority_recommendations(rows)
    text="".join(html)
    assert "Urgent" not in text
    assert text.count('>Monitor<')==2
    assert text.index("high-sku") < text.index("low-sku")
    assert "0 units in saved plan" in text


def test_category_colors_do_not_cycle_at_eighteen_categories():
    domain = [f"Category {i}" for i in range(25)]
    colors=[display._category_color(category,domain) for category in domain]
    assert len(set(colors)) == len(colors)
