"""Small, presentation-only helpers for approved analytics output tables."""

from __future__ import annotations
from html import escape

import pandas as pd
import streamlit as st
from utils.release_presentation import item_code_label, item_code, public_export, display_product
from utils.product_reference import identity_label


WARM_PALETTE = [
    "#FF5F00",  # Baby & Kids
    "#FFE45C",
    "#FF8C00",
    "#FFD000",
    "#FF6F1E",
    "#FFF09A",
    "#FFA500",
    "#F5C400",
    "#FF7F00",
    "#FFDC5E",
    "#E85D04",
    "#FFE990",
    "#FFB000",
    "#FFF3B0",
    "#F77F00",
    "#FFC300",
    "#FF9F1C",
    "#E6B800",
]
OTHER_CATEGORY_COLOR = "#D3C8BA"
CHART_CONFIG = {
    "view": {"stroke": "#E4DDD2"},
    "axis": {
        "labelColor": "#625C54",
        "titleColor": "#22201D",
        "gridColor": "#ECE6DC",
        "labelFont": "Inter, Segoe UI, Arial, sans-serif",
        "titleFont": "Inter, Segoe UI, Arial, sans-serif",
        "labelFontSize": 11,
        "titleFontSize": 12,
    },
    "legend": {
        "title": None,
        "orient": "right",
        "labelLimit": 220,
        "labelFontSize": 13,
        "symbolSize": 100,
        "rowPadding": 10,
        "offset": 34,
    },
}
VISUALIZATION_BORDER = "#E4DDD2"
VISUALIZATION_BACKGROUND = "#FFFFFF"
VISUALIZATION_PADDING = {
    "left": 24,
    "right": 24,
    "top": 15,
    "bottom": 15,
}


def _chart_height(height: int) -> int:
    return max(120, int(height) - VISUALIZATION_PADDING["top"] - VISUALIZATION_PADDING["bottom"])


def _visualization_chart_base(height: int) -> dict[str, object]:
    return {
        "background": VISUALIZATION_BACKGROUND,
        "padding": VISUALIZATION_PADDING,
        "height": _chart_height(height),
    }


def currency(value: object) -> str:
    """Format a supplied monetary value; no calculation is performed here."""
    return f"₱{float(value):,.2f}" if pd.notna(value) else "Not available"


def number(value: object, decimals: int = 0) -> str:
    return f"{float(value):,.{decimals}f}" if pd.notna(value) else "Not available"


def percent(value: object) -> str:
    return f"{float(value):.1%}" if pd.notna(value) else "Not available"


def _share_label(value: float) -> str:
    rounded = round(value, 1)
    return f"{int(rounded)}%" if rounded.is_integer() else f"{rounded:.1f}%"


def _category_color(category: object, domain: list[str]) -> str:
    category_text = str(category)
    if category_text not in domain:
        return OTHER_CATEGORY_COLOR
    position = domain.index(category_text)
    if position < len(WARM_PALETTE):
        return WARM_PALETTE[position]
    # Preserve the warm palette without cycling back to another category's color.
    import colorsys
    extra = position - len(WARM_PALETTE)
    rgb = colorsys.hsv_to_rgb((25 + (extra * 17) % 35) / 360, .78, .58 + .04 * (extra % 5))
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in rgb)


def render_category_mix(trends: pd.DataFrame, *, height: int = 360, limit: int = 6) -> bool:
    """Render category share of revenue from the approved sales-trends output."""
    needed = {"Category", "Net Revenue After Returns"}
    if trends is None or trends.empty or not needed.issubset(trends.columns):
        return False

    frame = trends.copy()
    frame["Net Revenue After Returns"] = pd.to_numeric(
        frame["Net Revenue After Returns"],
        errors="coerce",
    )

    category_domain = sorted(
        frame["Category"].dropna().astype(str).unique().tolist()
    )

    summary = (
        frame.dropna(subset=["Category", "Net Revenue After Returns"])
        .groupby("Category", as_index=False, sort=False)["Net Revenue After Returns"]
        .sum()
        .sort_values("Net Revenue After Returns", ascending=False)
    )

    summary = summary.loc[
        summary["Net Revenue After Returns"].gt(0)
    ].copy()

    total = float(summary["Net Revenue After Returns"].sum())

    if summary.empty or total <= 0:
        return False

    if len(summary) > limit:
        visible = summary.head(limit - 1).copy()

        other_value = summary.iloc[
            limit - 1:
        ]["Net Revenue After Returns"].sum()

        visible = pd.concat(
            [
                visible,
                pd.DataFrame(
                    [{
                        "Category": "Other",
                        "Net Revenue After Returns": other_value,
                    }]
                ),
            ],
            ignore_index=True,
        )
    else:
        visible = summary.head(limit).copy()

    visible["Share"] = (
        visible["Net Revenue After Returns"] / total * 100
    )

    visible["Color"] = visible["Category"].apply(
        lambda category: _category_color(
            category,
            category_domain,
        )
    )

    chart = {
        "mark": {
            "type": "arc",
            "innerRadius": 50,
            "outerRadius": 100,
        },

        "encoding": {
            "theta": {
                "field": "Share",
                "type": "quantitative",
            },
            "color": {
                "field": "Category",
                "type": "nominal",
                "scale": {
                    "domain": visible["Category"].astype(str).tolist(),
                    "range": visible["Color"].tolist(),
                },
                "legend": {
                    "title": None,
                    "orient": "right",
                    "direction": "vertical",
                    "labelLimit": 220,
                },
            },
            "tooltip": [
                {
                    "field": "Category",
                    "type": "nominal",
                    "title": "Category",
                },
                {
                    "field": "Share",
                    "type": "quantitative",
                    "title": "Share (%)",
                    "format": ".1f",
                },
                {
                    "field": "Net Revenue After Returns",
                    "type": "quantitative",
                    "title": "Net revenue (₱)",
                    "format": ",.2f",
                },
            ],
        },

        **_visualization_chart_base(height),

        "config": {
            **CHART_CONFIG,
            "legend": {
                **CHART_CONFIG["legend"],
                "orient": "right",
                "direction": "vertical",
                "layout": {
                    "right": {
                        "anchor": "middle",
                    },
                },
            },
        },
    }

    st.vega_lite_chart(
        visible,
        chart,
        width="stretch",
    )

    return True

def render_sales_trend(trends: pd.DataFrame, *, height: int = 360) -> bool:
    """Plot the existing category/month sales-trend output with DSS styling."""
    needed = {"Time", "Category", "Net Revenue After Returns"}

    if trends is None or trends.empty or not needed.issubset(trends.columns):
        return False

    frame = trends.copy()

    frame["Time"] = pd.to_datetime(
        frame["Time"],
        errors="coerce",
        utc=True,
    )

    frame["Net Revenue After Returns"] = pd.to_numeric(
        frame["Net Revenue After Returns"],
        errors="coerce",
    )

    frame = frame.dropna(
        subset=["Time", "Category", "Net Revenue After Returns"]
    )

    if frame.empty:
        return False

    categories = sorted(
        frame["Category"].astype(str).unique().tolist()
    )
    months = sorted(frame["Time"].dt.strftime("%Y-%m").unique())
    step = max(1, (len(months) + 10) // 11)
    labeled_months = sorted(set(months[::step]) | {months[-1]})
    month_ticks = [
        {"year": int(month[:4]), "month": int(month[5:]), "date": 1, "utc": True}
        for month in labeled_months
    ]

    chart = {
        "mark": {
            "type": "line",
            "point": {
                "filled": True,
                "size": 45,
            },
            "strokeWidth": 2.0,
        },

        "encoding": {
            "x": {
                "field": "Time",
                "type": "temporal",
                "title": "Month",
                "scale": {"type": "utc"},
                "axis": {
                    "format": "%b %Y",
                    "values": month_ticks,
                    "labelAngle": -35,
                    "labelOverlap": "greedy",
                    "labelFlush": True,
                },
            },

            "y": {
                "field": "Net Revenue After Returns",
                "type": "quantitative",
                "title": "Net revenue after returns (₱)",
                "axis": {
                    "format": ",.0f",
                },
            },

            "color": {
                "field": "Category",
                "type": "nominal",
                "title": "Category",
                "scale": {
                    "domain": categories,
                    "range": [_category_color(category, categories) for category in categories],
                },
                "legend": None,
            },

            "tooltip": [
                {
                    "field": "Category",
                    "type": "nominal",
                    "title": "Category",
                },
                {
                    "field": "Time",
                    "type": "temporal",
                    "title": "Month",
                    "format": "%B %Y",
                },
                {
                    "field": "Net Revenue After Returns",
                    "type": "quantitative",
                    "title": "Net revenue (₱)",
                    "format": ",.2f",
                },
                {
                    "field": "Gross Demand",
                    "type": "quantitative",
                    "title": "Gross demand",
                    "format": ",.0f",
                },
            ],
        },

        **_visualization_chart_base(height),


        "config": CHART_CONFIG,
    }

    st.vega_lite_chart(
        frame,
        chart,
        width="stretch",
    )

    return True


def product_chart_rows(products: pd.DataFrame, *, transactions=None, limit=10) -> pd.DataFrame:
    """Keep one bar per governed product identity, including source variations."""
    frame = products.copy()
    frame["Gross Revenue"] = pd.to_numeric(frame["Gross Revenue"], errors="coerce")
    frame = frame.dropna(subset=["Gross Revenue"]).nlargest(limit, "Gross Revenue").reset_index(drop=True)
    if transactions is not None and {"product_key", "Variation Name"}.issubset(transactions.columns) and "Product Key" in frame:
        lookup = transactions.loc[transactions["product_key"].isin(frame["Product Key"]), ["product_key", "Variation Name"]].copy()
        lookup["Variation Name"] = lookup["Variation Name"].fillna("").astype(str).str.strip()
        variations = lookup.groupby("product_key")["Variation Name"].agg(lambda values: " / ".join(sorted(set(values) - {""})))
        frame["Variation"] = frame["Product Key"].map(variations).fillna("")
    else:
        frame["Variation"] = frame.get("Variation", pd.Series("", index=frame.index)).fillna("")
    frame["Rank"] = range(1, len(frame) + 1)
    frame["Product / Variation"] = frame["Product"].astype(str) + frame["Variation"].map(lambda value: " / " + value if value else "")
    duplicate_labels = frame["Product / Variation"].duplicated(keep=False)
    frame.loc[duplicate_labels, "Product / Variation"] += " (rank " + frame.loc[duplicate_labels, "Rank"].astype(str) + ")"
    if "SKU" in frame:
        frame["SKU"] = frame["SKU"].fillna("Not recorded")
    return frame


def render_product_performance(products: pd.DataFrame, *, height: int = 310, limit: int = 10, transactions=None) -> bool:
    """Plot top products by the analytics pipeline's gross-revenue output."""
    needed = {"Product", "Gross Revenue"}
    if products is None or products.empty or not needed.issubset(products.columns):
        return False
    frame = product_chart_rows(products, transactions=transactions, limit=limit)
    if frame.empty:
        return False
    frame = public_export(frame)
    chart = {
        "mark": {"type": "bar", "cornerRadiusEnd": 3, "color": "#D9980F"},
        "encoding": {
            "y": {"field": "Product / Variation", "type": "nominal", "sort": "-x", "title": None, "axis": {"labelLimit": 190}},
            "x": {"field": "Gross Revenue", "type": "quantitative", "title": "Gross revenue (₱)", "axis": {"format": ",.0f"}},
            "tooltip": [
                {"field": "Product", "type": "nominal"},
                {"field": "Variation", "type": "nominal"},
                {"field": "Item Code", "type": "nominal"},
                {"field": "Product Reference", "type": "nominal"},
                {"field": "Category", "type": "nominal"},
                {"field": "Gross Revenue", "type": "quantitative", "title": "Gross revenue (₱)", "format": ",.2f"},
                {"field": "Net Inventory Demand", "type": "quantitative", "title": "Net demand", "format": ",.0f"},
            ],
        },

        **_visualization_chart_base(height),
        "config": CHART_CONFIG,
    }
    st.vega_lite_chart(frame, chart, width="stretch")
    return True


def render_risk_summary(risk: pd.DataFrame, *, height: int = 240) -> bool:
    """Render a supplied risk-module result, never a UI-derived risk calculation."""
    if risk is None or risk.empty:
        return False
    level_column = next((column for column in ("stock_out_risk_level", "Stock-Out Risk Level", "Stock-Out Risk", "Risk Level") if column in risk.columns), None)
    if level_column is None:
        return False
    risk_order = [
        "Critical",
        "High",
        "Medium",
        "Low",
        "No Forecast Demand",
        "Insufficient Stock Data",
    ]
    summary = risk.groupby(level_column, dropna=False).size().rename("Products").reset_index().rename(columns={level_column: "Risk level"})
    summary["Risk level"] = summary["Risk level"].astype(str)
    summary["Sort"] = summary["Risk level"].map(
        {level: index for index, level in enumerate(risk_order)}
    ).fillna(len(risk_order))
    summary = summary.sort_values(["Sort", "Risk level"]).drop(columns="Sort")
    chart_height = min(height, max(120, len(summary) * 42))
    chart = {
        "mark": {"type": "bar", "cornerRadiusEnd": 3},
        "encoding": {
            "y": {
                "field": "Risk level",
                "type": "nominal",
                "sort": risk_order,
                "title": None,
                "axis": {"labelLimit": 155},
            },
            "x": {
                "field": "Products",
                "type": "quantitative",
                "title": "Products",
                "axis": {"format": ",.0f"},
            },
            "color": {
                "field": "Risk level",
                "type": "nominal",
                "legend": None,
                "scale": {
                    "domain": risk_order,
                    "range": ["#8F3329", "#B84F3F", "#C99416", "#3D7A53", "#356F8C", "#81786D"],
                },
            },
            "tooltip": [{"field": "Risk level", "type": "nominal"}, {"field": "Products", "type": "quantitative"}],
        },

        "padding": {
                            "left": 24,
                            "right": 24,
                            "top": 15,
                            "bottom": 15,
                        },

        "height": chart_height,
        "padding": {"left": 4, "right": 10, "top": 8, "bottom": 6},
        "config": CHART_CONFIG,
    }
    st.vega_lite_chart(summary, chart, width="stretch")
    return True


def render_priority_recommendations(recommendations: pd.DataFrame, *, height: int = 310, limit: int = 4, historical: bool = False) -> bool:
    """Render the highest-priority rows from replenishment recommendations."""
    needed = {"Product", "Recommended Quantity"}
    if recommendations is None or recommendations.empty or not needed.issubset(recommendations.columns):
        return False

    frame = recommendations.copy()
    frame["Recommended Quantity"] = pd.to_numeric(frame["Recommended Quantity"], errors="coerce")
    frame = frame.dropna(subset=["Product", "Recommended Quantity"])
    if frame.empty:
        return False

    positive_recommendations = frame.loc[frame["Recommended Quantity"].gt(0)].copy()
    if not positive_recommendations.empty:
        frame = positive_recommendations

    priority_order = {"Immediate": 0, "High": 1, "Medium": 2, "Low": 3}
    if "Recommendation Priority" in frame:
        frame["_priority_sort"] = frame["Recommendation Priority"].map(priority_order).fillna(4)
    elif "Priority Level" in frame:
        frame["_priority_sort"] = frame["Priority Level"].map(priority_order).fillna(4)
    else:
        frame["_priority_sort"] = 4
    frame["_rank_sort"] = pd.to_numeric(frame.get("Priority Rank", pd.Series(index=frame.index, dtype=float)), errors="coerce").fillna(float("inf"))
    frame = frame.sort_values(
        ["_priority_sort", "Recommended Quantity", "_rank_sort", "Product"],
        ascending=[True, False, True, True], kind="stable",
    ).head(limit)

    rows: list[str] = []
    for _, row in frame.iterrows():
        product = escape(display_product(row))
        quantity = number(row["Recommended Quantity"])
        priority = row.get("Recommendation Priority")
        if row["Recommended Quantity"] <= 0:
            badge_text = "Monitor"
        elif pd.isna(priority) or str(priority).strip() in {"", "None", "nan"}:
            badge_text = "Review"
        else:
            badge_text = {"Immediate": "Urgent", "High": "Urgent", "Medium": "Medium", "Low": "Low"}.get(str(priority), str(priority))
        sku = row.get("SKU")
        identity = f'<div class="priority-units">{escape(identity_label(row))}</div>'
        badge = escape(("Historical · " if historical else "") + badge_text)
        rows.append(
            '<div class="priority-row">'
            f'<div class="priority-item"><div class="priority-product">{product}</div>'
            f'{identity}<div class="priority-units">{quantity} units in saved plan</div></div>'
            f'<span class="priority-badge">{badge}</span>'
            '</div>'
        )

    st.markdown(
        (
            '<section class="priority-list" '
            f'style="height:{int(height)}px; border-color:{VISUALIZATION_BORDER} !important; '
            f'background:{VISUALIZATION_BACKGROUND} !important;">'
            f'{"".join(rows)}'
            '</section>'
        ),
        unsafe_allow_html=True,
    )
    return True
