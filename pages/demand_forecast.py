from __future__ import annotations

from datetime import date, datetime, timedelta
from html import escape
import os
import logging
from pathlib import Path
import re

import pandas as pd
import streamlit as st
from utils.display_export import cached_public_csv
from utils.restock_explain import display_quantity
from utils.release_presentation import item_code, item_code_label, public_export, attach_verified_variation, display_product, record_code_verified
from utils.restock_guidance import before_restock

from category_scope import scope_notice
from utils.display_filters import (
    approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, supports_date, exact_product_filter,
)
from utils.forecast_view import historical_sku_prices, reliability_by_sku
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    kpi_card,
    page_hero_header,
    page_eyebrow,
    render_page_shell,
)
from utils.forecast_display import format_metric, render_forecast_accuracy
from utils.historical_forecast_view import render_historical_forecast_evaluation, render_local_scenario_holdout
from utils.icons import icon_svg as _project_icon_svg

_EXTRA_ICONS = {
    "trending_up": '<polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4M17 3v4M3 10h18"/>',
    "shopping_cart": '<circle cx="9" cy="20" r="1"/><circle cx="19" cy="20" r="1"/><path d="M2 3h2l3 13h13l2-10H5"/>',
    "wallet": '<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M3 9h18M15 13h6"/>',
    "package": '<path d="m12 2 9 5-9 5-9-5 9-5ZM3 7v10l9 5 9-5V7M12 12v10"/>',
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "bar_chart": '<path d="M4 20V12h4v8M10 20V8h4v12M16 20V4h4v16"/>',
    "pie_chart": '<path d="M12 2v10h10A10 10 0 0 0 12 2Z"/><path d="M10 4a9 9 0 1 0 10 10H10Z"/>',
    "list": '<path d="M9 6h12M9 12h12M9 18h12"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
}

def icon_svg(name: str, size: int = 18, color: str = "currentColor", **kwargs) -> str:
    """Use the existing icon library and supplement missing Gemini design icons."""
    if name not in _EXTRA_ICONS:
        return _project_icon_svg(name, size=size, color=color, **kwargs)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(size)}" height="{int(size)}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{escape(color, quote=True)}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{_EXTRA_ICONS[name]}</svg>'
    )


try:
    from utils.forecast_table import sku_forecast_horizon, sku_forecast_table, forecast_period_units
except ImportError:
    sku_forecast_horizon = None
    sku_forecast_table = None

from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    get_data_status,
    get_forecast_error_message,
    get_forecast_results,
    forecast_authority_changed,
    ensure_prescriptive_results_loaded,
    get_prepared_transactions,
    has_valid_forecast_for_active_dataset,
)

# ==============================================================================
# SESSION STATE KEYS & CONSTANTS (PRESERVED FROM EXISTING BACKEND)
# ==============================================================================
CATEGORY_KEY = "forecast_selected_category"
METHOD_KEY = "forecast_selected_method"
PERIOD_KEY = "forecast_period_select"
SEARCH_KEY = "sku_forecast_search"
SEASONAL_PATTERN = "Seasonal"

APPROVED_METHODS = (
    "Moving Average",
    "Exponential Smoothing",
    "Linear Regression",
)

ALL_CATEGORIES_LABEL = "All Categories"


# ==============================================================================
# DATA NORMALIZATION & BACKEND HELPER FUNCTIONS (PRESERVED)
# ==============================================================================
def _frame(value: object) -> pd.DataFrame:
    return value if isinstance(value, pd.DataFrame) else pd.DataFrame()


def _without_seasonal(frame: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame()
    result = frame.copy()
    if "Method" in result.columns:
        result = result[
            ~result["Method"]
            .astype(str)
            .str.contains(SEASONAL_PATTERN, case=False, na=False)
        ]
    return result.reset_index(drop=True)


def available_categories(results: dict[str, object]) -> list[str]:
    return approved_categories(results)


def available_methods(
    results: dict[str, object],
    selected_category: str,
) -> list[str]:
    methods: list[str] = []
    for key in (
        "validation_metrics",
        "best_methods",
        "forecast_output",
        "validation_detail",
        "parameter_search",
    ):
        frame = _without_seasonal(_frame(results.get(key)))
        if frame.empty or "Method" not in frame.columns:
            continue
        if "Category" in frame.columns and selected_category != ALL_CATEGORIES_LABEL:
            frame = frame.loc[
                frame["Category"].astype(str).eq(selected_category)
            ]
        methods.extend(frame["Method"].dropna().astype(str).tolist())
    return list(APPROVED_METHODS)


def _chart_data(
    results: dict[str, object],
    category: str,
    method: str,
) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []
    validation = _without_seasonal(
        _frame(results.get("category_validation_detail"))
    )
    if (
        not validation.empty
        and {"Category", "Time", "Method", "Actual", "Forecast"}.issubset(
            validation.columns
        )
    ):
        val_sub = validation.copy()
        if category != ALL_CATEGORIES_LABEL:
            val_sub = val_sub.loc[val_sub["Category"].astype(str).eq(category)]
        val_sub = val_sub.loc[val_sub["Method"].astype(str).eq(method)].copy()

        actual = val_sub[["Time", "Actual"]].copy()
        actual["Time"] = pd.to_datetime(actual["Time"], errors="coerce")
        actual["Demand"] = pd.to_numeric(actual["Actual"], errors="coerce")
        actual = (
            actual.dropna(subset=["Time", "Demand"])
            .groupby("Time", as_index=False)["Demand"]
            .sum()
        )
        if not actual.empty:
            actual["Series"] = "Historical / Actual"
            rows.append(actual)

        forecast_val = val_sub[["Time", "Forecast"]].copy()
        forecast_val["Time"] = pd.to_datetime(
            forecast_val["Time"], errors="coerce"
        )
        forecast_val["Demand"] = pd.to_numeric(
            forecast_val["Forecast"], errors="coerce"
        )
        forecast_val = (
            forecast_val.dropna(subset=["Time", "Demand"])
            .groupby("Time", as_index=False)["Demand"]
            .sum()
        )
        if not forecast_val.empty:
            forecast_val["Series"] = f"Forecast ({method})"
            rows.append(forecast_val)

    forecast = _without_seasonal(_frame(results.get("forecast_output")))
    if (
        not forecast.empty
        and {"Category", "Time", "Method", "Forecast"}.issubset(forecast.columns)
    ):
        fut_sub = forecast.copy()
        if category != ALL_CATEGORIES_LABEL:
            fut_sub = fut_sub.loc[fut_sub["Category"].astype(str).eq(category)]
        fut_sub = fut_sub.loc[fut_sub["Method"].astype(str).eq(method)].copy()

        fut_sub["Time"] = pd.to_datetime(fut_sub["Time"], errors="coerce")
        fut_sub["Demand"] = pd.to_numeric(fut_sub["Forecast"], errors="coerce")
        fut_sub = (
            fut_sub.dropna(subset=["Time", "Demand"])
            .groupby("Time", as_index=False)["Demand"]
            .sum()
        )
        if not fut_sub.empty:
            fut_sub["Series"] = f"Forecast ({method})"
            rows.append(fut_sub)

    if len(rows) < 2:
        return pd.DataFrame(columns=["Time", "Demand", "Series"])

    return pd.concat(rows, ignore_index=True).sort_values("Time", kind="stable")


def _zero_demand_message(
    results: dict[str, object],
    category: str,
    method: str,
) -> str | None:
    forecast = _without_seasonal(_frame(results.get("forecast_output")))
    if (
        forecast.empty
        or not {"Category", "Time", "Method", "Forecast"}.issubset(forecast.columns)
    ):
        return None
    subset = forecast.copy()
    if category != ALL_CATEGORIES_LABEL:
        subset = subset.loc[subset["Category"].astype(str).eq(category)]
    subset = subset.loc[subset["Method"].astype(str).eq(method)]
    if subset.empty:
        return None
    values = pd.to_numeric(subset["Forecast"], errors="coerce")
    if values.empty or not values.notna().any():
        return None
    if float(values.max()) == 0.0 and float(values.min()) == 0.0:
        return (
            "Demand forecasts help identify expected product movement "
            "and support informed inventory planning. Actual demand may differ from "
            "forecasted values."
        )
    return None


def _accuracy_table(
    results: dict[str, object],
    category: str,
) -> pd.DataFrame:
    metrics = _without_seasonal(_frame(results.get("validation_metrics")))
    if metrics.empty or "Method" not in metrics.columns:
        return pd.DataFrame()
    if "Category" in metrics.columns and category != ALL_CATEGORIES_LABEL:
        metrics = metrics.loc[metrics["Category"].astype(str).eq(category)]

    metric_columns = [
        column
        for column in ("MAE", "RMSE", "MAPE", "R2")
        if column in metrics.columns
    ]
    if not metric_columns:
        return pd.DataFrame()

    table = (
        metrics[["Method", *metric_columns]]
        .assign(
            **{
                column: pd.to_numeric(metrics[column], errors="coerce")
                for column in metric_columns
            }
        )
        .groupby("Method", as_index=False)[metric_columns]
        .mean()
    )

    best = _without_seasonal(_frame(results.get("best_methods")))
    selected_counts = pd.Series(dtype="int64")
    if not best.empty and "Method" in best.columns:
        if "Category" in best.columns and category != ALL_CATEGORIES_LABEL:
            best = best.loc[best["Category"].astype(str).eq(category)]
        selected_counts = best["Method"].dropna().astype(str).value_counts()

    total_skus = metrics["SKU"].nunique() if "SKU" in metrics.columns else 0

    def status_for(method: object) -> str:
        selected = int(selected_counts.get(str(method), 0))
        if selected <= 0:
            return ""
        if total_skus > 1 and selected < total_skus:
            return f"Selected for {selected} SKU(s)"
        return "Selected"

    table["Status"] = table["Method"].map(status_for)
    table = table.rename(columns={"R2": "R2"})

    display_columns = ["Method", "MAE", "RMSE", "MAPE", "R2", "Status"]
    for column in display_columns:
        if column not in table.columns:
            table[column] = pd.NA

    method_order = {
        method: index for index, method in enumerate(APPROVED_METHODS)
    }
    table["_method_order"] = table["Method"].map(method_order)
    table = (
        table.loc[table["_method_order"].notna()]
        .sort_values("_method_order", kind="stable")
    )
    return table[display_columns]


# ==============================================================================
# ENHANCED DATA EXTRACTION FOR REDESIGNED VISUAL COMPONENTS (REAL DATA ONLY)
# ==============================================================================
def _build_sku_category_and_price_maps(
    results: dict[str, object],
    tx_data: pd.DataFrame | None,
) -> tuple[dict[str, str], dict[str, str], dict[str, float], dict[str, float]]:
    """
    Build lookup maps from real backend tables (prepared transactions, validation_metrics,
    best_methods, forecast_output) so we can display Category, Expected Sales (PHP),
    and per-SKU Reliability without inventing any data.
    """
    sku_to_cat: dict[str, str] = {}
    prod_to_cat: dict[str, str] = {}
    sku_to_price: dict[str, float] = {}
    prod_to_price: dict[str, float] = {}

    for key in ("best_methods", "validation_metrics", "forecast_output"):
        df = _frame(results.get(key))
        if df.empty or "Category" not in df.columns:
            continue
        if "SKU" in df.columns:
            sub = df[["SKU", "Category"]].dropna()
            for _, row in sub.iterrows():
                s = str(row["SKU"]).strip()
                c = str(row["Category"]).strip()
                if s and c and s not in sku_to_cat:
                    sku_to_cat[s] = c
        if "Product" in df.columns:
            sub = df[["Product", "Category"]].dropna()
            for _, row in sub.iterrows():
                p = str(row["Product"]).strip()
                c = str(row["Category"]).strip()
                if p and c and p not in prod_to_cat:
                    prod_to_cat[p] = c

    if isinstance(tx_data, pd.DataFrame) and not tx_data.empty:
        cat_col = next(
            (c for c in ("Category", "Product Category", "category") if c in tx_data.columns),
            None,
        )
        sku_col = next(
            (c for c in ("SKU", "Parent SKU", "sku") if c in tx_data.columns),
            None,
        )
        prod_col = next(
            (c for c in ("Product", "Product Name", "Item Name") if c in tx_data.columns),
            None,
        )
        price_col = next(
            (
                c
                for c in (
                    "Deal Price",
                    "Products' Price Paid by Buyer (PHP)",
                    "Original Price",
                    "Unit Price",
                    "Price",
                )
                if c in tx_data.columns
            ),
            None,
        )

        if cat_col and sku_col:
            for _, row in tx_data[[sku_col, cat_col]].dropna().drop_duplicates().iterrows():
                s = str(row[sku_col]).strip()
                c = str(row[cat_col]).strip()
                if s and c and s not in sku_to_cat:
                    sku_to_cat[s] = c

        if cat_col and prod_col:
            for _, row in tx_data[[prod_col, cat_col]].dropna().drop_duplicates().iterrows():
                p = str(row[prod_col]).strip()
                c = str(row[cat_col]).strip()
                if p and c and p not in prod_to_cat:
                    prod_to_cat[p] = c

        if price_col:
            prices = pd.to_numeric(tx_data[price_col], errors="coerce")
            valid_mask = prices.notna() & (prices > 0)
            if sku_col and valid_mask.any():
                grp = (
                    tx_data.loc[valid_mask]
                    .assign(_p=prices[valid_mask])
                    .groupby(sku_col)["_p"]
                    .mean()
                )
                for s_key, val in grp.items():
                    sku_to_price[str(s_key).strip()] = float(val)
            if prod_col and valid_mask.any():
                grp = (
                    tx_data.loc[valid_mask]
                    .assign(_p=prices[valid_mask])
                    .groupby(prod_col)["_p"]
                    .mean()
                )
                for p_key, val in grp.items():
                    prod_to_price[str(p_key).strip()] = float(val)

    return sku_to_cat, prod_to_cat, sku_to_price, prod_to_price


def _build_sku_reliability_map(results: dict[str, object]) -> dict[str, float]:
    return reliability_by_sku(results)


def _extract_daily_sku_series(
    sku_tbl: pd.DataFrame,
    horizon: tuple[datetime, datetime] | None,
    results: dict[str, object] | None = None,
) -> pd.DataFrame:
    """Aggregate actual forecast_output daily values for the currently filtered SKUs.

    sku_forecast_table() returns a 7-day summary and a Forecast Detail string,
    not seven numeric date columns. Use the source daily rows instead.
    """
    columns = ["SortKey", "DateLabel", "DayName", "AxisLabel", "Demand"]
    if sku_tbl.empty or not isinstance(results, dict):
        return pd.DataFrame(columns=columns)
    forecast = _without_seasonal(_frame(results.get("forecast_output")))
    required = {"SKU", "Method", "Time", "Forecast"}
    if forecast.empty or not required.issubset(forecast.columns):
        return pd.DataFrame(columns=columns)
    keys = ["SKU", "Method"] + (["Category"] if "Category" in forecast and "Category" in sku_tbl else [])
    eligible = sku_tbl[keys].drop_duplicates()
    forecast = forecast.merge(eligible, on=keys, how="inner")
    forecast["Time"] = pd.to_datetime(forecast["Time"], errors="coerce").dt.normalize()
    forecast["Forecast"] = pd.to_numeric(forecast["Forecast"], errors="coerce")
    forecast = forecast.dropna(subset=["Time", "Forecast"])
    if horizon is not None:
        start, finish = pd.Timestamp(horizon[0]), pd.Timestamp(horizon[1])
        forecast = forecast.loc[forecast["Time"].between(start, finish)]
    if forecast.empty:
        return pd.DataFrame(columns=columns)
    daily = forecast.groupby("Time", as_index=False)["Forecast"].sum()
    daily = daily.sort_values("Time", kind="stable")
    daily["SortKey"] = daily["Time"]
    daily["DateLabel"] = daily["Time"].dt.strftime("%b %-d") if False else daily["Time"].map(
        lambda d: f"{d:%b} {d.day}"
    )
    daily["DayName"] = daily["Time"].dt.strftime("(%a)")
    daily["AxisLabel"] = daily["DateLabel"] + " " + daily["DayName"]
    daily["Demand"] = daily["Forecast"]
    return daily[columns].reset_index(drop=True)


def _past_sales_comparison(
    daily_df: pd.DataFrame,
    tx_data: pd.DataFrame | None,
    filtered_sku_tbl: pd.DataFrame,
    sku_mapping: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Actual sales for the preceding seven days, aligned by day position only.

    The original transaction dates are retained for tooltips; historical values
    are never represented as sales occurring on forecast dates.
    """
    if daily_df.empty or not isinstance(tx_data, pd.DataFrame) or tx_data.empty:
        return pd.DataFrame()
    date_col = next((c for c in (
        "Date", "Order Date", "Order Creation Date", "Order Created Time",
        "Order Date/Time", "Transaction Date", "date", "order_date",
        "order_date_local", "created_at", "Time",
    ) if c in tx_data.columns), None)
    qty_col = next((c for c in (
        "Quantity", "Quantity Sold", "Units Sold", "Sales Quantity",
        "Product Quantity", "Qty", "quantity", "qty", "Units",
    ) if c in tx_data.columns), None)
    if not date_col or not qty_col or "SKU" not in filtered_sku_tbl.columns:
        return pd.DataFrame()
    valid_skus = set(filtered_sku_tbl["SKU"].dropna().astype(str).str.strip())
    if (
        isinstance(sku_mapping, pd.DataFrame)
        and {"SKU", "product_key"}.issubset(sku_mapping.columns)
        and "product_key" in tx_data.columns
    ):
        valid_keys = set(
            sku_mapping.loc[sku_mapping["SKU"].astype(str).str.strip().isin(valid_skus), "product_key"]
            .dropna()
            .astype(str)
        )
        subset = tx_data.loc[tx_data["product_key"].astype(str).isin(valid_keys), [date_col, qty_col] + (["Order Status"] if "Order Status" in tx_data.columns else [])].copy()
    else:
        sku_col = next((c for c in ("SKU", "Parent SKU", "sku") if c in tx_data.columns), None)
        if not sku_col:
            return pd.DataFrame()
        subset = tx_data.loc[tx_data[sku_col].astype(str).str.strip().isin(valid_skus), [date_col, qty_col] + (["Order Status"] if "Order Status" in tx_data.columns else [])].copy()
    subset["_date"] = pd.to_datetime(subset[date_col], errors="coerce").dt.normalize()
    subset["_units"] = pd.to_numeric(subset[qty_col], errors="coerce")
    if "Order Status" in subset.columns:
        from sales_processing import completed_sales_quantity
        subset["_units"] = completed_sales_quantity(subset["Order Status"], subset["_units"], subset["_date"])
    subset = subset.dropna(subset=["_date", "_units"])
    if subset.empty:
        return pd.DataFrame()
    forecast_start = pd.Timestamp(daily_df["SortKey"].min()).normalize()
    preceding_dates = pd.date_range(end=forecast_start - pd.Timedelta(days=1), periods=len(daily_df), freq="D")
    subset = subset.loc[subset["_date"].isin(preceding_dates)]
    if subset.empty:
        return pd.DataFrame()
    actuals = subset.groupby("_date")["_units"].sum()
    comparison = daily_df[["DateLabel", "DayName"]].copy()
    comparison["PastSales"] = [float(actuals.get(d, 0.0)) for d in preceding_dates]
    comparison["PastSalesDate"] = [f"{d:%b} {d.day}, {d.year}" for d in preceding_dates]
    return comparison


# ==============================================================================
# SCOPED CSS STYLING — MATCHING REFERENCE IMAGE DESIGN SYSTEM
# ==============================================================================
def _inject_forecast_styles() -> None:
    st.markdown(
        """
        <style>
        /* Scope styling to Sales Forecast workspace without breaking global page shell */
        .tesph-sf-root {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #1A2234;
        }

        /* Section A: Hero Header Card with Soft Gold Waves on Right */
        .tesph-sf-hero {
            position: relative;
            overflow: hidden;
            display: flex;
            align-items: center;
            gap: 1.15rem;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.1rem;
            border-radius: 16px;
            background: linear-gradient(105deg, #FFFDF9 0%, #FFF9EB 58%, #F9E6B8 100%);
            border: 1px solid #F0E4C8;
            box-shadow: 0 2px 10px rgba(183, 134, 24, 0.05);
        }
        .tesph-sf-hero::before {
            content: "";
            position: absolute;
            right: -40px;
            top: -30px;
            width: 340px;
            height: 180px;
            background: radial-gradient(ellipse at center, rgba(235, 184, 72, 0.28) 0%, rgba(235, 184, 72, 0.0) 72%);
            pointer-events: none;
        }
        .tesph-sf-hero::after {
            content: "";
            position: absolute;
            right: 40px;
            bottom: -55px;
            width: 280px;
            height: 140px;
            background: radial-gradient(ellipse at center, rgba(217, 155, 22, 0.22) 0%, rgba(217, 155, 22, 0.0) 70%);
            pointer-events: none;
        }
        .tesph-sf-hero-icon {
            position: relative;
            z-index: 1;
            width: 56px;
            height: 56px;
            min-width: 56px;
            border-radius: 14px;
            background: linear-gradient(145deg, #F4C44E 0%, #D99612 100%);
            box-shadow: 0 6px 14px rgba(217, 150, 18, 0.25);
            display: flex;
            align-items: center;
            justify-content: center;
            color: #FFFFFF;
        }
        .tesph-sf-hero-text {
            position: relative;
            z-index: 1;
        }
        .tesph-sf-hero-title {
            margin: 0;
            font-size: 1.75rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            color: #162033;
            line-height: 1.18;
        }
        .tesph-sf-hero-sub {
            margin: 0.25rem 0 0 0;
            font-size: 0.92rem;
            font-weight: 450;
            color: #4A5568;
            line-height: 1.4;
        }

        /* Section B: Forecast Options Container */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) {
            background: linear-gradient(180deg, #FFFFFF 0%, #FFFBF2 100%) !important;
            border: 1px solid #EAE2D3 !important;
            border-radius: 16px !important;
            padding: 1.1rem 1.35rem 1.25rem 1.35rem !important;
            box-shadow: 0 2px 8px rgba(22, 32, 51, 0.03) !important;
            margin-bottom: 1.1rem !important;
        }
        .tesph-sf-options-header {
            display: flex;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.55rem;
            margin-bottom: 0.45rem;
        }
        .tesph-sf-options-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            color: #D99612;
        }
        .tesph-sf-options-title {
            font-size: 1.05rem;
            font-weight: 750;
            color: #162033;
            margin: 0;
        }
        .tesph-sf-options-sub {
            font-size: 0.85rem;
            color: #64748B;
            margin-left: 0.25rem;
        }
        .tesph-sf-field-label {
            font-size: 0.82rem;
            font-weight: 600;
            color: #334155;
            margin-top: 8px
            margin-bottom: 0.32rem;
            display: block;
        }

        /* Style inputs & selectboxes inside Forecast Options */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) div[data-baseweb="select"] > div,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) div[data-baseweb="input"] {
            min-height: 42px !important;
            height: 42px !important;
            background-color: #FFFFFF !important;
            border: 1px solid #DCE1E8 !important;
            border-radius: 10px !important;
            box-shadow: 0 1px 2px rgba(16, 24, 40, 0.03) !important;
            font-size: 0.88rem !important;
            color: #1E293B !important;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) div[data-baseweb="select"] > div:hover,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) div[data-baseweb="input"]:hover {
            border-color: #D99612 !important;
        }

        /* Generate Forecast Button (Gold Gradient) */
        div.st-key-sf_generate_btn button {
            min-height: 42px !important;
            height: 42px !important;
            border-radius: 10px !important;
            border: 1px solid #C9860A !important;
            background: linear-gradient(135deg, #E8AC1E 0%, #CF8A08 100%) !important;
            color: #FFFFFF !important;
            font-weight: 700 !important;
            font-size: 0.88rem !important;
            box-shadow: 0 3px 8px rgba(207, 138, 8, 0.25) !important;
            transition: all 0.15s ease-in-out !important;
        }
        div.st-key-sf_generate_btn button:hover {
            background: linear-gradient(135deg, #F0B629 0%, #B87805 100%) !important;
            box-shadow: 0 4px 12px rgba(207, 138, 8, 0.35) !important;
        }
        div.st-key-sf_generate_btn button p {
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }

        /* Reset Button (White with Gold Border & Text) */
        div.st-key-sf_reset_btn button {
            min-height: 42px !important;
            height: 42px !important;
            border-radius: 10px !important;
            border: 1px solid #E5C88B !important;
            background: #FFFFFF !important;
            color: #8A5A00 !important;
            font-weight: 650 !important;
            font-size: 0.88rem !important;
            box-shadow: 0 1px 2px rgba(16, 24, 40, 0.03) !important;
        }
        div.st-key-sf_reset_btn button:hover {
            background: #FFF9EB !important;
            border-color: #D99612 !important;
        }

        /* Section C: Four Forecast Summary Cards */
        .tesph-sf-kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 1rem;
            margin-bottom: 1.15rem;
        }
        @media (max-width: 1100px) {
            .tesph-sf-kpi-grid {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }
        @media (max-width: 640px) {
            .tesph-sf-kpi-grid {
                grid-template-columns: 1fr;
            }
        }
        .tesph-sf-kpi-card {
            position: relative;
            overflow: hidden;
            display: flex;
            align-items: flex-start;
            gap: 0.9rem;
            padding: 1.15rem 1.2rem;
            border-radius: 16px;
            background: linear-gradient(145deg, #FEFEFD 0%, #FDF9F4 55%, #FEF3D4 100%);
            border: 1px solid #EFE4CE;
            box-shadow: 0 2px 8px rgba(22, 32, 51, 0.03);
            min-height: 126px;
        }
        .tesph-sf-kpi-card::after {
            content: "";
            position: absolute;
            right: -18px;
            bottom: -24px;
            width: 130px;
            height: 75px;
            background: radial-gradient(ellipse at center, rgba(235, 184, 72, 0.20) 0%, rgba(235, 184, 72, 0) 72%);
            pointer-events: none;
        }
        .tesph-sf-kpi-icon-circle {
            width: 44px;
            height: 44px;
            min-width: 44px;
            border-radius: 50%;
            background: #FFF6DF;
            border: 1px solid #F3DFB0;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #D48E0C;
            margin-top: 0.1rem;
        }
        .tesph-sf-kpi-body {
            flex: 1;
            min-width: 0;
            position: relative;
            z-index: 1;
        }
        .tesph-sf-kpi-label {
            font-size: 0.82rem;
            font-weight: 600;
            color: #334155;
            margin-bottom: 0.25rem;
        }
        .tesph-sf-kpi-value {
            font-size: 1.55rem;
            font-weight: 800;
            color: #162033;
            line-height: 1.18;
            letter-spacing: -0.02em;
            word-break: break-word;
        }
        .tesph-sf-kpi-value-product {
            font-size: 1.05rem;
            font-weight: 750;
            color: #162033;
            line-height: 1.25;
            margin-top: 0.1rem;
            margin-bottom: 0.2rem;
        }
        .tesph-sf-kpi-sub {
            margin-top: 0.35rem;
            font-size: 0.79rem;
            color: #475569;
            display: flex;
            align-items: center;
            gap: 0.3rem;
            flex-wrap: wrap;
        }
        .tesph-sf-badge-good {
            display: inline-flex;
            align-items: center;
            gap: 0.25rem;
            color: #15803D;
            font-weight: 650;
        }
        .tesph-sf-badge-warn {
            display: inline-flex;
            align-items: center;
            gap: 0.25rem;
            color: #B45309;
            font-weight: 650;
        }

        /* Section D: Two Chart Containers */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-chart-left-marker),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-chart-right-marker) {
            background: #FFFFFF !important;
            border: 1px solid #EAE2D3 !important;
            border-radius: 16px !important;
            padding: 1.15rem 1.3rem 1.1rem 1.3rem !important;
            box-shadow: 0 2px 8px rgba(22, 32, 51, 0.03) !important;
        }
        .tesph-sf-card-header-row {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 0.75rem;
            margin-bottom: 0.65rem;
            flex-wrap: wrap;
        }
        .tesph-sf-card-title-group {
            display: flex;
            align-items: flex-start;
            gap: 0.6rem;
        }
        .tesph-sf-card-title-icon {
            color: #D99612;
            margin-top: 0.15rem;
            display: inline-flex;
        }
        .tesph-sf-card-title {
            margin: 0;
            font-size: 1.05rem;
            font-weight: 750;
            color: #162033;
            line-height: 1.25;
        }
        .tesph-sf-card-sub {
            margin: 0.15rem 0 0 0;
            font-size: 0.82rem;
            color: #64748B;
            line-height: 1.35;
        }
        .tesph-sf-inline-legend {
            display: flex;
            align-items: center;
            gap: 1.1rem;
            font-size: 0.8rem;
            color: #475569;
            font-weight: 550;
            padding-top: 0.2rem;
        }
        .tesph-sf-legend-dot {
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 50%;
            margin-right: 0.35rem;
        }

        /* Donut Category Breakdown Legend */
        .tesph-sf-donut-legend {
            display: flex;
            flex-direction: column;
            justify-content: center;
            gap: 0.75rem;
            padding-top: 1.3rem;
        }
        .tesph-sf-donut-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.5rem;
            font-size: 0.84rem;
        }
        .tesph-sf-donut-name {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            color: #334155;
            font-weight: 550;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .tesph-sf-donut-pct {
            font-weight: 750;
            color: #162033;
            white-space: nowrap;
        }

        /* Section E: Product Forecast Table Container */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-table-marker) {
            background: #FFFFFF !important;
            border: 1px solid #EAE2D3 !important;
            border-radius: 16px !important;
            padding: 1.2rem 1.35rem 1.35rem 1.35rem !important;
            box-shadow: 0 2px 8px rgba(22, 32, 51, 0.03) !important;
            margin-top: 0.4rem !important;
        }

        /* Custom HTML Product Forecast Table matching screenshot */
        .tesph-sf-table-wrap {
            width: 100%;
            overflow-x: auto;
            border: 1px solid #EFE7D6;
            border-radius: 12px;
            margin-top: 0.4rem;
        }
        table.tesph-sf-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.88rem;
            color: #1E293B;
            background: #FFFFFF;
        }
        table.tesph-sf-table thead tr {
            background: #FBF4E4;
            border-bottom: 1px solid #EDE2CA;
        }
        table.tesph-sf-table th {
            padding: 0.78rem 1rem;
            font-weight: 700;
            font-size: 0.82rem;
            color: #334155;
            text-align: left;
            white-space: nowrap;
        }
        table.tesph-sf-table th.num,
        table.tesph-sf-table td.num {
            text-align: right;
        }
        table.tesph-sf-table th.center,
        table.tesph-sf-table td.center {
            text-align: center;
        }
        table.tesph-sf-table tbody tr {
            border-bottom: 1px solid #F1ECE1;
            transition: background-color 0.12s ease;
        }
        table.tesph-sf-table tbody tr:last-child {
            border-bottom: none;
        }
        table.tesph-sf-table tbody tr:hover {
            background: #FFFDF7;
        }
        table.tesph-sf-table td {
            padding: 0.85rem 1rem;
            vertical-align: middle;
        }
        .tesph-sf-rank {
            font-weight: 750;
            color: #334155;
            width: 44px;
        }
        .tesph-sf-prod-cell {
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }
        .tesph-sf-prod-thumb {
            width: 36px;
            height: 36px;
            min-width: 36px;
            border-radius: 8px;
            background: #FFF8E7;
            border: 1px solid #F2E2BE;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #D48E0C;
        }
        .tesph-sf-prod-name {
            font-weight: 600;
            color: #162033;
            line-height: 1.35;
        }
        .tesph-sf-prod-sku {
            font-size: 0.75rem;
            color: #64748B;
            margin-top: 1px;
        }
        .tesph-sf-cat-text {
            color: #334155;
            font-weight: 500;
        }
        .tesph-sf-num-strong {
            font-weight: 750;
            color: #162033;
            font-variant-numeric: tabular-nums;
        }
        .tesph-sf-rel-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.3rem;
            padding: 0.24rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
        }
        .tesph-sf-rel-high {
            background: #DCFCE7;
            color: #15803D;
        }
        .tesph-sf-rel-med {
            background: #FEF3C7;
            color: #B45309;
        }
        .tesph-sf-rel-low {
            background: #FEE2E2;
            color: #B91C1C;
        }
        .tesph-sf-rel-na {
            background: #F1F5F9;
            color: #64748B;
        }

        /* Method selector pills inside expandable model section */
        .forecast-method-row {
            margin-top: 0.15rem;
        }
        .forecast-method-row div[data-testid="stButton"] > button {
            min-height: 2.15rem !important;
            border-radius: 0.38rem !important;
            font-size: 0.76rem !important;
            font-weight: 700 !important;
            box-shadow: none !important;
        }

/* Sales Forecast finishing pass */
.tesph-sf-hero {background:transparent!important;border:0!important;box-shadow:none!important;padding:0.35rem 0.15rem 0.55rem!important;margin-bottom:0.6rem!important;min-height:88px}
.tesph-sf-hero::before,.tesph-sf-hero::after{display:none!important}
.tesph-sf-hero-title{font-size:2rem!important}
.tesph-sf-hero-icon{width:64px!important;height:64px!important;min-width:64px!important}
.tesph-sf-card-title-group{align-items:center!important;gap:0.8rem!important}
.tesph-sf-card-title-icon{width:32px;min-width:32px;display:flex!important;align-items:center!important;justify-content:center!important;margin-top:0!important}
.tesph-sf-card-title-icon svg{width:27px!important;height:27px!important;flex-shrink:0}
.tesph-sf-card-title{font-size:1.08rem!important}
.tesph-sf-card-sub{margin-top:0.2rem!important}
table.tesph-sf-table th:first-child,table.tesph-sf-table td:first-child{min-width:62px!important;width:62px!important;white-space:nowrap!important;word-break:keep-all!important;overflow-wrap:normal!important}
table.tesph-sf-table td.tesph-sf-rank{white-space:nowrap!important;word-break:keep-all!important;font-variant-numeric:tabular-nums}
.st-key-sf_generate_btn button{background:linear-gradient(180deg,#f2b831 0%,#cf8900 100%)!important;color:#fff!important;border:0!important;width:100%!important;white-space:nowrap!important;min-width:0!important;padding:0 0.55rem!important}
.st-key-sf_generate_btn button *, .st-key-sf_generate_btn button p,.st-key-sf_generate_btn button span,.st-key-sf_generate_btn button svg{color:#fff!important;fill:currentColor!important;opacity:1!important;font-size:0.82rem!important}
.st-key-sf_generate_btn button svg{width:17px!important;height:17px!important}
.st-key-sf_reset_btn button{background:#fff!important;color:#a46c07!important;border:1px solid #e6c99b!important}
.st-key-sf_reset_btn button *{color:#a46c07!important}
.tesph-sf-kpi-card{min-height:125px!important}
@media(max-width:1150px){.st-key-sf_generate_btn button{font-size:0.76rem!important}}


/* V2 reference-matched options: consistent one-line fields and gold actions */
.st-key-sf_generate_btn button,
[class*="st-key-sf_generate_btn"] button,
[class*="st-key-sf_generate_btn"] [data-testid="stBaseButton-primary"]{
 background:linear-gradient(180deg,#f6bc39 0%,#df9900 55%,#c88300 100%)!important;
 border:1px solid #d99813!important;box-shadow:0 4px 10px #b9791733!important;
 color:#fff!important;-webkit-text-fill-color:#fff!important;
 opacity:1!important;visibility:visible!important;
 display:flex!important;align-items:center!important;justify-content:center!important;
 min-height:44px!important;height:44px!important;padding:0 7px!important;
 white-space:nowrap!important;font-size:12px!important;font-weight:750!important;
}
[class*="st-key-sf_generate_btn"] button *,[class*="st-key-sf_generate_btn"] button p,
[class*="st-key-sf_generate_btn"] button span,[class*="st-key-sf_generate_btn"] button svg{
 color:#fff!important;-webkit-text-fill-color:#fff!important;opacity:1!important;
 visibility:visible!important;fill:currentColor!important;font-size:12px!important;
}
[class*="st-key-sf_generate_btn"] button [data-testid="stIconMaterial"]{font-size:18px!important;color:white!important;-webkit-text-fill-color:white!important}
[class*="st-key-sf_reset_btn"] button{min-height:44px!important;height:44px!important}
/* CSS-drawn icons remain visible even if inline SVG is stripped by HTML sanitization */
.tesph-sf-hero-icon svg,.tesph-sf-kpi-icon-circle svg,.tesph-sf-card-title-icon svg,.tesph-sf-options-icon svg{display:none!important}
.tesph-sf-hero-icon::before,.tesph-sf-kpi-icon-circle::before,.tesph-sf-card-title-icon::before,.tesph-sf-options-icon::before{
 content:"";display:block;flex-shrink:0;background-position:center;background-size:contain;background-repeat:no-repeat;
}
.tesph-sf-hero-icon::before{width:35px;height:35px}
.tesph-sf-kpi-icon-circle::before{width:25px;height:25px}
.tesph-sf-card-title-icon::before{width:28px;height:28px}
.tesph-sf-options-icon::before{width:21px;height:21px}
.tesph-sf-card-title-group{align-items:center!important}
.tesph-sf-card-title-icon{min-width:35px!important;width:35px!important}
.tesph-sf-options-header{margin-bottom:0.1rem!important}
.tesph-sf-options-sub{font-size:0.79rem!important}
.tesph-sf-field-label{margin-bottom:0.18rem!important}
/* Do not allow Streamlit's internal vertical spacing to inflate the filter bar */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker){padding:0.85rem 1.1rem 0.75rem!important;margin-bottom:0.85rem!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stHorizontalBlock"]{align-items:end!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stVerticalBlock"]{gap:0.3rem!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="select"]>div,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="input"]{height:44px!important;min-height:44px!important;border-radius:10px!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="select"] span{white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important}
.tesph-sf-hero-icon::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23ffffff%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpolyline%20points%3D%223%2017%209%2011%2013%2015%2021%207%22%2F%3E%3Cpolyline%20points%3D%2215%207%2021%207%2021%2013%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-options-icon::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d99612%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%225%22%20width%3D%2218%22%20height%3D%2216%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M7%203v4M17%203v4M3%2010h18%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-kpi-card:nth-child(1) .tesph-sf-kpi-icon-circle::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23ed6007%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%229%22%20cy%3D%2220%22%20r%3D%221%22%2F%3E%3Ccircle%20cx%3D%2219%22%20cy%3D%2220%22%20r%3D%221%22%2F%3E%3Cpath%20d%3D%22M2%203h2l3%2013h13l2-10H5%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-kpi-card:nth-child(2) .tesph-sf-kpi-icon-circle::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d48e0c%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%225%22%20width%3D%2218%22%20height%3D%2215%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M3%209h18M15%2013h6%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-kpi-card:nth-child(3) .tesph-sf-kpi-icon-circle::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d48e0c%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m12%202%209%205-9%205-9-5%209-5ZM3%207v10l9%205%209-5V7M12%2012v10%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-kpi-card:nth-child(4) .tesph-sf-kpi-icon-circle::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%230878cc%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%229%22%2F%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%225%22%2F%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%221%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-chart-left-marker + .tesph-sf-card-header-row .tesph-sf-card-title-icon::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d99612%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M4%2020V12h4v8M10%2020V8h4v12M16%2020V4h4v16%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-chart-right-marker + .tesph-sf-card-header-row .tesph-sf-card-title-icon::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d99612%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M12%202v10h10A10%2010%200%200%200%2012%202Z%22%2F%3E%3Cpath%20d%3D%22M10%204a9%209%200%201%200%2010%2010H10Z%22%2F%3E%3C%2Fsvg%3E")!important}
.tesph-sf-table-marker + .tesph-sf-card-header-row .tesph-sf-card-title-icon::before{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d99612%22%20stroke-width%3D%222%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M9%206h12M9%2012h12M9%2018h12%22%2F%3E%3Ccircle%20cx%3D%224%22%20cy%3D%226%22%20r%3D%221%22%2F%3E%3Ccircle%20cx%3D%224%22%20cy%3D%2212%22%20r%3D%221%22%2F%3E%3Ccircle%20cx%3D%224%22%20cy%3D%2218%22%20r%3D%221%22%2F%3E%3C%2Fsvg%3E")!important}


/* Product Forecast reference-matched compact header and table */
.tesph-sf-product-heading{display:flex!important;align-items:center!important;gap:13px!important;margin:0!important;padding:0!important;min-height:43px!important}
.tesph-sf-product-heading-icon{display:flex!important;align-items:center!important;justify-content:center!important;flex:0 0 35px!important;width:35px!important;height:38px!important;gap:3px;color:#dd9700!important}
.tesph-sf-product-heading-icon::before,.tesph-sf-product-heading-icon::after{
    content:"";
    width:10px;
    height:4px;
    border-radius:1px;
    background:currentColor;
    box-shadow:0 -9px currentColor,0 9px currentColor;
}
.tesph-sf-product-heading-copy{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:2px!important;margin:0!important;padding:0!important}
.tesph-sf-product-heading-copy h3{margin:0!important;padding:0!important;font-size:18px!important;line-height:1.2!important;color:#111c34!important;font-weight:750!important}
.tesph-sf-product-heading-copy p{margin:0!important;padding:0!important;font-size:12px!important;line-height:1.3!important;color:#526079!important}
.tesph-sf-product-package-symbol{font-size:25px!important;line-height:1!important;color:#d48e0c!important;-webkit-text-fill-color:#d48e0c!important;display:block!important}
.tesph-sf-prod-thumb{width:35px!important;height:35px!important;flex:0 0 35px!important;background:#fff8e9!important}
.tesph-sf-prod-cell{gap:9px!important}
.tesph-sf-table th{padding:10px 12px!important}
.tesph-sf-table td{padding:10px 12px!important}
.tesph-sf-table-wrap{margin-top:6px!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-table-marker){padding:14px 16px 16px!important}


/* V4: Reference-accurate KPI gradient and outline cube product icons */
.tesph-sf-kpi-card{background:linear-gradient(125deg,#ffffff 0%,#ffffff 60%,#fff8e8 79%,#fff0c8 100%)!important;border:1px solid #efe5d6!important;box-shadow:0 3px 10px rgba(94,61,11,.055)!important;min-height:126px!important;border-radius:17px!important;}
.tesph-sf-kpi-card::after{background:radial-gradient(ellipse at 100% 100%,rgba(255,214,116,.25),transparent 70%)!important;right:-10px!important;bottom:-20px!important;}
.tesph-sf-kpi-icon-circle{background:linear-gradient(140deg,#fffaf0,#fff0c7)!important;border:0!important;width:48px!important;height:48px!important;min-width:48px!important;}
.tesph-sf-kpi-label{color:#101b31!important;font-weight:650!important;font-size:.8rem!important;}
.tesph-sf-kpi-value{color:#0d172b!important;font-weight:800!important;}
.tesph-sf-kpi-grid{gap:14px!important;}
.tesph-sf-prod-thumb{background:transparent!important;border:0!important;width:39px!important;height:39px!important;min-width:39px!important;display:flex!important;align-items:center!important;justify-content:center!important;}
.tesph-sf-product-package-symbol{display:block!important;width:26px!important;height:26px!important;background-image:var(--tesph-cube-icon)!important;background-size:contain!important;background-position:center!important;background-repeat:no-repeat!important;}


/* V5: Product icon tiles and reference-aligned Forecast Options */
.tesph-sf-prod-thumb{width:34px!important;height:34px!important;min-width:34px!important;border-radius:8px!important;background:#fbf7ee!important;border:1px solid #ebdfc9!important;box-shadow:none!important;display:inline-flex!important;align-items:center!important;justify-content:center!important}
.tesph-sf-product-package-symbol{width:19px!important;height:19px!important;background-size:19px 19px!important}
/* Tighter label-to-dropdown distance without changing backend widget labels. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) .tesph-sf-field-label{margin-bottom:0!important;line-height:1.15!important;font-size:12px!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stVerticalBlock"]{gap:0.45rem!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stColumn"] [data-testid="stVerticalBlock"] {
    gap: 0rem !important;
}
/* ONLY the two dropdown labels: move text down 8px without moving controls. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker)
.tesph-sf-dropdown-label {
    position: relative !important;
    top: 8px !important;
}
/* Same clean white treatment for dropdowns and search box. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="select"] > div,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="input"]{background:#fff!important;background-color:#fff!important;border:1px solid #e0e4e9!important;border-radius:10px!important;box-shadow:0 1px 2px rgba(20,30,50,.035)!important;min-height:42px!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="select"] > div *,
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-baseweb="input"] input{color:#243249!important}
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stInputIcon"]{color:#58667b!important}
/* Align all controls on the same baseline. */

/* Align all controls on the same baseline. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker) [data-testid="stHorizontalBlock"] {
    align-items: end !important;
}


/* ==========================================
   SALES FORECAST - CLEAN WHITE INPUTS
   ========================================== */

/* Entire dropdown control */
div[data-testid="stSelectbox"] [data-baseweb="select"],
div[data-testid="stSelectbox"] [data-baseweb="select"] > div,
div[data-testid="stSelectbox"] [role="combobox"] {
    background: #FFFFFF !important;
    background-color: #FFFFFF !important;
}

/* White dropdown including arrow area */
div[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    border: 1px solid #E0E4E9 !important;
    border-radius: 10px !important;
    overflow: hidden !important;
}

/* Remove separate gray arrow background */
div[data-testid="stSelectbox"] [data-baseweb="select"] > div > div {
    background: transparent !important;
    background-color: transparent !important;
}

/* Dropdown arrow icon */
div[data-testid="stSelectbox"] svg {
    color: #243249 !important;
}

/* Search bar - entire outer container */
div[data-testid="stTextInput"] [data-baseweb="input"] {
    background: #FFFFFF !important;
    background-color: #FFFFFF !important;
    border: 1px solid #E0E4E9 !important;
    border-radius: 10px !important;
    overflow: hidden !important;
}

/* Search icon wrapper */
div[data-testid="stTextInput"] [data-baseweb="input"] > div {
    background: transparent !important;
    background-color: transparent !important;
}

/* Search input itself */
div[data-testid="stTextInput"] input {
    background: transparent !important;
    background-color: transparent !important;
}

/* Search icon color */
div[data-testid="stTextInput"] svg {
    color: #58667B !important;
}

/* Focus border */
div[data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within,
div[data-testid="stTextInput"] [data-baseweb="input"]:focus-within {
    border-color: #D6A34A !important;
}


/* Reference-matched Sales Forecast controls and explanatory cards; page-local only. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(.tesph-sf-options-marker){background:linear-gradient(125deg,#fffdfb,#fcf8f4)!important;border:1px solid #eadfd3!important;border-radius:17px!important;padding:1rem 1.25rem 1.15rem!important;box-shadow:none!important}
.tesph-sf-options-header{display:grid!important;grid-template-columns:32px auto!important;column-gap:10px!important;row-gap:1px!important;align-items:center!important;margin-bottom:.65rem!important}
.tesph-sf-options-icon{grid-row:1/3!important;align-self:start!important;margin-top:2px!important}
.tesph-sf-options-title{font-size:1.13rem!important;font-weight:800!important;color:#2b1b1b!important}
.tesph-sf-options-sub{grid-column:2!important;margin:0!important;font-size:.79rem!important;color:#5d5552!important}
.tesph-sf-field-label{color:#2e2320!important;font-weight:700!important;font-size:.8rem!important}
.tesph-sf-reference-period{position:relative;isolation:isolate;overflow:hidden;display:flex;align-items:center;gap:20px;padding:17px 26px;margin:15px 0;border:1px solid #e9d8bf;border-radius:16px;background:linear-gradient(105deg,#fff9ef 0%,#fffdf9 68%,#fff0d6 100%);color:#2c1d1c}
.tesph-sf-reference-period:after{content:"";position:absolute;z-index:-1;right:-25px;bottom:-55px;width:310px;height:105px;background:#f7cf88;opacity:.38;border-radius:55% 45% 0 0;transform:rotate(-12deg)}
.tesph-sf-reference-period-icon{display:flex;flex-shrink:0;color:#bc770f}
.tesph-sf-reference-period-copy h3,.tesph-sf-reference-explainer h3{margin:0;font-size:1.08rem;font-weight:800;line-height:1.4;color:#2a1a1b}
.tesph-sf-reference-period-copy p{margin:2px 0 0;font-size:.79rem;line-height:1.5;color:#544a47}
.tesph-sf-reference-explainer{display:grid;grid-template-columns:1.75fr 1fr;gap:16px;padding:13px 12px;margin:0 0 16px;border:1px solid #eadfd4;border-radius:17px;background:linear-gradient(120deg,#fffaf4,#fffdfa);color:#291c1c}
.tesph-sf-reference-explainer h3{display:flex;align-items:center;gap:10px;margin:0 0 14px 5px}
.tesph-sf-reference-explainer h3 span{display:inline-flex}
.tesph-sf-reference-what{min-width:0}
.tesph-sf-reference-included{min-width:0;border-left:1px solid #d7bba3;padding-left:15px}
.tesph-sf-reference-features{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}
.tesph-sf-reference-feature,.tesph-sf-reference-included-card{display:flex;align-items:center;gap:11px;min-width:0;min-height:70px;padding:11px 12px;border-radius:13px;background:linear-gradient(130deg,#fff5e9,#f9efe6)}
.tesph-sf-reference-feature>span{display:inline-flex;flex-shrink:0}
.tesph-sf-reference-feature strong,.tesph-sf-reference-included-card strong{display:block;font-size:.83rem;font-weight:800;line-height:1.35}
.tesph-sf-reference-feature p,.tesph-sf-reference-included-card p{margin:2px 0 0;font-size:.71rem;line-height:1.45;color:#4b4542}
.tesph-sf-reference-included-card{background:linear-gradient(125deg,#fff7e9,#f6f0e6)}
.tesph-sf-reference-box{font-size:28px;flex-shrink:0}
.tesph-sf-reference-check{margin-left:auto;background:#35a34a;color:white;width:21px;height:21px;display:grid;place-items:center;border-radius:50%;font-weight:800;flex-shrink:0}
@media(max-width:1000px){.tesph-sf-reference-explainer{grid-template-columns:1fr}.tesph-sf-reference-included{border-left:0;border-top:1px solid #d7bba3;padding:12px 0 0}}
@media(max-width:640px){.tesph-sf-reference-features{grid-template-columns:1fr}.tesph-sf-reference-period{padding:15px;gap:12px}.tesph-sf-reference-explainer{padding:12px}}

/* Exact reference styling for the two forecast explanation sections. */
.tesph-sf-reference-period{min-height:73px!important;margin:14px 0 15px!important;padding:12px 22px!important;gap:17px!important;border:1px solid #eadbc9!important;border-radius:16px!important;background:linear-gradient(110deg,#fff7eb 0%,#fffaf5 68%,#fff0d8 100%)!important;box-shadow:0 1px 2px rgba(77,48,18,.035)!important}
.tesph-sf-reference-period:before{content:"";position:absolute;z-index:-1;right:-34px;bottom:-55px;width:295px;height:105px;border-radius:55% 60% 0 0;background:#f9d59c;opacity:.52;transform:rotate(-14deg)}
.tesph-sf-reference-period:after{right:60px!important;bottom:-79px!important;width:230px!important;height:100px!important;opacity:.33!important;background:#f3bd73!important;transform:rotate(10deg)!important}
.tesph-sf-reference-period-icon{width:46px!important;min-width:46px!important;align-items:center!important;justify-content:center!important}
.tesph-sf-reference-period-icon svg{display:block!important;width:35px!important;height:35px!important;stroke:#bd7a0b!important;fill:none!important}
.tesph-sf-reference-period-copy h3{font-size:17px!important;font-weight:800!important;line-height:1.35!important;color:#28191b!important}
.tesph-sf-reference-period-copy p{font-size:12px!important;line-height:1.5!important;color:#4b4543!important}
.tesph-sf-reference-explainer{grid-template-columns:minmax(0,1.72fr) minmax(0,1fr)!important;gap:12px!important;margin:0 0 14px!important;padding:13px 12px 12px!important;border-radius:16px!important;border:1px solid #e9ded2!important;background:linear-gradient(120deg,#fffbf6,#fffdfa)!important}
.tesph-sf-reference-explainer h3{font-size:17px!important;font-weight:800!important;margin:0 0 13px 5px!important;gap:10px!important}
.tesph-sf-reference-explainer h3 svg{width:24px!important;height:24px!important;display:block!important;stroke:#c9820d!important;fill:none!important}
.tesph-sf-reference-included{padding-left:13px!important;border-left:1px solid #d7bba3!important}
.tesph-sf-reference-features{gap:7px!important}
.tesph-sf-reference-feature,.tesph-sf-reference-included-card{min-height:73px!important;gap:10px!important;padding:10px 11px!important;border-radius:13px!important;background:linear-gradient(130deg,#fff4e8,#f9eee5)!important}
.tesph-sf-reference-feature>span{width:39px!important;min-width:39px!important;align-items:center!important;justify-content:center!important}
.tesph-sf-reference-feature>span svg{display:block!important;width:32px!important;height:32px!important;stroke:#d48a0b!important;fill:none!important}
.tesph-sf-reference-feature strong,.tesph-sf-reference-included-card strong{font-size:12.5px!important;font-weight:800!important;color:#291b1c!important}
.tesph-sf-reference-feature p,.tesph-sf-reference-included-card p{font-size:11px!important;line-height:1.45!important;color:#4b4542!important}
.tesph-sf-reference-included-card{background:linear-gradient(120deg,#fff5e6,#f6f0e6)!important}
.tesph-sf-reference-box{display:flex!important;align-items:center!important;justify-content:center!important;flex:0 0 42px!important;width:42px!important;height:42px!important;font-size:0!important}
.tesph-sf-reference-box svg{display:block!important;width:35px!important;height:35px!important;stroke:#c9820d!important;fill:none!important}
.tesph-sf-reference-check{width:21px!important;height:21px!important;background:#35a34a!important}
.tesph-sf-reference-check svg{display:block!important;width:15px!important;height:15px!important;stroke:white!important;stroke-width:3!important;fill:none!important}
@media(max-width:1000px){.tesph-sf-reference-explainer{grid-template-columns:1fr!important}.tesph-sf-reference-included{border-left:0!important;border-top:1px solid #d7bba3!important;padding:12px 0 0!important}}
@media(max-width:640px){.tesph-sf-reference-features{grid-template-columns:1fr!important}.tesph-sf-reference-period{padding:13px!important;gap:9px!important}.tesph-sf-reference-explainer{padding:12px!important}}

/* V3: guaranteed visible reference-style outline icons, scoped to forecast overview. */
 .tesph-sf-options-header{grid-template-columns:32px minmax(0,1fr)!important;align-items:center!important}
.tesph-sf-options-icon{grid-row:1/3!important;align-self:center!important;margin-top:0!important}
 .tesph-sf-options-icon,.tesph-sf-reference-period-icon,.tesph-sf-reference-explainer h3 span,.tesph-sf-reference-feature>span,.tesph-sf-reference-box,.tesph-sf-reference-check{position:relative!important}
 .tesph-sf-options-icon svg,.tesph-sf-reference-period-icon svg,.tesph-sf-reference-explainer h3 span svg,.tesph-sf-reference-feature>span svg,.tesph-sf-reference-box svg,.tesph-sf-reference-check svg{display:none!important}
.tesph-sf-options-icon::after{content:""!important;display:block!important;flex:none!important;width:22px!important;height:22px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%225%22%20width%3D%2218%22%20height%3D%2216%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M7%203v4M17%203v4M3%2010h18%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-period-icon::after{content:""!important;display:block!important;flex:none!important;width:36px!important;height:36px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%225%22%20width%3D%2218%22%20height%3D%2216%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M7%203v4M17%203v4M3%2010h18%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-what h3 span::after{content:""!important;display:block!important;flex:none!important;width:25px!important;height:25px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M2%2012s3.6-7%2010-7%2010%207%2010%207-3.6%207-10%207S2%2012%202%2012Z%22%2F%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%223%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-included h3 span::after{content:""!important;display:block!important;flex:none!important;width:25px!important;height:25px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m12%202%209%205-9%205-9-5%209-5ZM3%207v10l9%205%209-5V7M12%2012v10%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-feature:nth-child(1)>span::after{content:""!important;display:block!important;flex:none!important;width:33px!important;height:33px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M3%2017%209%2011l4%204%208-9M15%206h6v6%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-feature:nth-child(2)>span::after{content:""!important;display:block!important;flex:none!important;width:33px!important;height:33px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m8%203%205%203-5%203-5-3%205-3ZM3%206v6l5%203%205-3V6M8%209v6M16%209l5%203-5%203-5-3%205-3ZM11%2012v6l5%203%205-3v-6M16%2015v6%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-feature:nth-child(3)>span::after{content:""!important;display:block!important;flex:none!important;width:33px!important;height:33px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m5%2010%204-7m10%207-4-7M3%2010h18l-2%2011H5L3%2010ZM9%2014v4m6-4v4%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-box::after{content:""!important;display:block!important;flex:none!important;width:36px!important;height:36px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23c9810b%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m12%202%209%205-9%205-9-5%209-5ZM3%207v10l9%205%209-5V7M12%2012v10%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
.tesph-sf-reference-check::after{content:""!important;display:block!important;flex:none!important;width:16px!important;height:16px!important;background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23fff%22%20stroke-width%3D%222.2%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m5%2012%204%204L19%206%22%2F%3E%3C%2Fsvg%3E")!important;background-position:center!important;background-repeat:no-repeat!important;background-size:contain!important;opacity:1!important;visibility:visible!important}
@media(max-width:640px){.tesph-sf-reference-included{border-left:0!important;border-top:1px solid #d7bba3!important;padding:12px 0 0!important}}
        /* V4: single calendar glyph; prevent the older ::before fallback from duplicating it. */
.tesph-sf-options-icon::before{content:none!important;display:none!important;background-image:none!important}
.tesph-sf-options-icon::after{width:24px!important;height:24px!important}
.tesph-sf-options-header{grid-template-columns:34px minmax(0,1fr)!important;column-gap:12px!important;align-items:center!important}
.tesph-sf-options-icon{display:flex!important;align-items:center!important;justify-content:center!important;grid-row:1/3!important;align-self:center!important}
/* Soft cream-to-honey gradients echoing the Forecast Period banner. */
.tesph-sf-reference-feature{background:linear-gradient(110deg,#fffaf3 0%,#fff7eb 55%,#ffefd5 100%)!important;border:1px solid rgba(225,186,126,.20)!important}
.tesph-sf-reference-included-card{background:linear-gradient(110deg,#fffaf3 0%,#fff7eb 55%,#ffefd5 100%)!important;border:1px solid rgba(225,186,126,.20)!important}
/* V6: Compact the large gap above the Sales Forecast heading only. */
section[data-testid="stMain"] .block-container:has(.tesph-sf-hero),
[data-testid="stMainBlockContainer"]:has(.tesph-sf-hero) {
    padding-top: 0 !important;
}
/* The page shell can reserve vertical space before the first content block.
   Pull the hero and following content up together, without changing other pages. */
.tesph-sf-root:has(> .tesph-sf-hero) {
    margin-top: -6rem !important;
}
@media (max-width: 768px) {
    .tesph-sf-root:has(> .tesph-sf-hero) {
        margin-top: -1rem !important;
    }
}

/* Reference-matched summary cards: only the four forecast KPIs. */
.tesph-sf-kpi-grid {align-items:stretch;grid-auto-rows:1fr;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px!important;container-type:inline-size;}
.tesph-sf-kpi-grid .tesph-sf-kpi-card {box-sizing:border-box;isolation:isolate;min-width:0;min-height:258px!important;height:100%;margin:0;gap:25px;padding:28px 32px!important;background:linear-gradient(145deg,#ffffff 0%,#fdfaf6 57%,#fff1db 100%)!important;border:1px solid #f5d4ac!important;border-radius:20px!important;box-shadow:none!important;align-items:flex-start;}
.tesph-sf-kpi-grid .tesph-sf-kpi-card::before,.tesph-sf-kpi-grid .tesph-sf-kpi-card::after {content:none!important;display:none!important;background:none!important;}
.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle {box-sizing:border-box;flex:0 0 69px;width:69px!important;height:69px!important;min-width:69px!important;margin:0;border:0!important;border-radius:17px!important;background:#fdf2de!important;box-shadow:none!important;}
.tesph-sf-kpi-grid .tesph-sf-kpi-card:nth-child(1) .tesph-sf-kpi-icon-circle {background:#fce9e1!important;color:#ed6007!important;}
.tesph-sf-kpi-grid .tesph-sf-kpi-card:nth-child(4) .tesph-sf-kpi-icon-circle {background:#e1f1fc!important;color:#0878cc!important;}
.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle::before {width:41px!important;height:41px!important;}
.tesph-sf-kpi-grid .tesph-sf-kpi-body {min-width:0;align-self:flex-start;padding-top:10px;}
.tesph-sf-kpi-grid .tesph-sf-kpi-label {font-size:21px!important;font-weight:800!important;color:#10152e!important;line-height:1.25;margin:0 0 22px;overflow-wrap:break-word;}
.tesph-sf-kpi-grid .tesph-sf-kpi-value {font-size:38px!important;line-height:1.12;font-weight:800!important;letter-spacing:-.025em;color:#10152e!important;overflow-wrap:anywhere;}
.tesph-sf-kpi-grid .tesph-sf-kpi-value-product {overflow-wrap:anywhere;}
.tesph-sf-kpi-grid .tesph-sf-kpi-sub {font-size:19px;line-height:1.45;margin-top:14px;color:#34435b;overflow-wrap:anywhere;}
.tesph-sf-kpi-grid .tesph-sf-kpi-sub :is(.tesph-sf-badge-good,.tesph-sf-badge-warn) {display:inline;font-weight:400;color:#34435b;}
@container (max-width:1550px) {.tesph-sf-kpi-grid .tesph-sf-kpi-card{gap:18px;padding:22px 20px!important;min-height:225px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle{flex-basis:56px;width:56px!important;height:56px!important;min-width:56px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle::before{width:34px!important;height:34px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-label{font-size:17px!important;margin-bottom:17px}.tesph-sf-kpi-grid .tesph-sf-kpi-value{font-size:30px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-sub{font-size:15px;}}
@container (max-width:1300px) {.tesph-sf-kpi-grid .tesph-sf-kpi-card{gap:13px;padding:17px 15px 24px!important;min-height:190px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle{flex-basis:48px;width:48px!important;height:48px!important;min-width:48px!important;border-radius:14px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle::before{width:30px!important;height:30px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-label{font-size:14px!important;margin-bottom:14px}.tesph-sf-kpi-grid .tesph-sf-kpi-value{font-size:25px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-sub{font-size:13px;}}
@container (max-width:970px) {.tesph-sf-kpi-grid .tesph-sf-kpi-card{gap:10px;padding:14px 12px 22px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle{flex-basis:40px;width:40px!important;height:40px!important;min-width:40px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-icon-circle::before{width:26px!important;height:26px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-value{font-size:21px!important}.tesph-sf-kpi-grid .tesph-sf-kpi-label{font-size:13px!important;}}
@media(max-width:1100px){.tesph-sf-kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:640px){.tesph-sf-kpi-grid{grid-template-columns:1fr;gap:12px!important;}.tesph-sf-kpi-grid .tesph-sf-kpi-card{min-height:150px!important;}}
/* Stretch the two existing chart cards, never their Vega charts or nested legend columns. */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(1) .st-key-sf_chart_left):has(> [data-testid="stColumn"]:nth-child(2) .st-key-sf_chart_right) {
    align-items:stretch!important;
}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(1) .st-key-sf_chart_left):has(> [data-testid="stColumn"]:nth-child(2) .st-key-sf_chart_right) > [data-testid="stColumn"] {
    display:flex; flex-direction:column; min-width:0; align-self:stretch!important;
}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(1) .st-key-sf_chart_left):has(> [data-testid="stColumn"]:nth-child(2) .st-key-sf_chart_right) > [data-testid="stColumn"] :is([data-testid="stVerticalBlock"],[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stLayoutWrapper"]):has(:is(.st-key-sf_chart_left,.st-key-sf_chart_right)) {
    display:flex; flex-direction:column; flex:1 1 auto; min-width:0;
}
:is(.st-key-sf_chart_left,.st-key-sf_chart_right) {
    flex:1 1 auto; min-width:0; box-sizing:border-box;
}
/* Let the empty panel occupy the remaining height of the right chart card. */
.st-key-sf_chart_right :is([data-testid="stVerticalBlock"],[data-testid="stLayoutWrapper"],[data-testid="stElementContainer"],[data-testid="stHtml"]):has(.tesph-sf-category-empty):not(:has(.tesph-sf-chart-right-marker)) {display:flex;flex-direction:column;flex:1 1 auto;min-width:0;}
.st-key-sf_chart_right .tesph-sf-category-empty {flex:1 1 auto;min-width:0;}
/* Product Forecast: compact reference-style gold navigation bar. */
.st-key-sf_pagination {box-sizing:border-box;min-width:0;background:#fcf9f6!important;border:1px solid #eee2d4!important;border-radius:12px!important;padding:12px 15px!important;align-items:center!important;justify-content:space-between!important;gap:10px!important;flex-wrap:wrap!important;}
.st-key-sf_pagination :is(.st-key-sf_pagination_numbers,.st-key-sf_pagination_summary){align-items:center!important;gap:6px!important;flex-wrap:wrap!important;min-width:0;}
.st-key-sf_pagination_numbers {justify-content:center!important;}
.st-key-sf_pagination .tesph-product-page-summary {display:flex;align-items:center;justify-content:center;gap:9px;white-space:nowrap;color:#59677d;font-size:12px;line-height:1.2;padding:0 12px;border-left:1px solid #efdfcb;border-right:1px solid #efdfcb;}
.st-key-sf_pagination .tesph-product-page-summary strong{color:#162033;font-weight:750;}
.st-key-sf_pagination .tesph-sf-pagination-box{width:26px;height:26px;display:grid;place-items:center;border:1px solid #f4e6cd;border-radius:7px;background:#fff6e5;color:#d68d00;flex:none;}
.st-key-sf_pagination .tesph-sf-pagination-box::before{content:"";width:16px;height:16px;background:center/contain no-repeat url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d68d00%22%20stroke-width%3D%221.7%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m12%202%209%205-9%205-9-5%209-5ZM3%207v10l9%205%209-5V7M12%2012v10%22%2F%3E%3C%2Fsvg%3E");}
.st-key-sf_pagination .tesph-sf-pagination-ellipsis{display:flex;align-items:center;justify-content:center;min-width:16px;height:28px;color:#64748b;font-size:14px;}
.st-key-sf_pagination :is(.st-key-sf_prev_page,.st-key-sf_next_page,[class*="st-key-sf_page_number_"]) button {min-height:29px!important;height:29px!important;border-radius:7px!important;font-size:12px!important;font-weight:650!important;padding:3px 12px!important;white-space:nowrap;text-shadow:none!important;filter:none!important;box-shadow:none!important;}
.st-key-sf_pagination [class*="st-key-sf_page_number_"] button{min-width:28px!important;padding:3px 7px!important;background:#fcfaf7!important;border:1px solid #eee3d4!important;color:#334155!important;}
.st-key-sf_pagination :is(.st-key-sf_prev_page,.st-key-sf_next_page) button:not(:disabled),.st-key-sf_pagination [class*="st-key-sf_page_number_"] button:is([kind="primary"],[data-testid="stBaseButton-primary"]){background:#db9300!important;border:1px solid #db9300!important;color:#fff!important;}
.st-key-sf_pagination :is(.st-key-sf_prev_page,.st-key-sf_next_page) button:not(:disabled):hover,.st-key-sf_pagination [class*="st-key-sf_page_number_"] button:is([kind="primary"],[data-testid="stBaseButton-primary"]):hover{background:#c78300!important;border-color:#c78300!important;}
.st-key-sf_pagination [class*="st-key-sf_page_number_"] button:is([kind="secondary"],[data-testid="stBaseButton-secondary"]):hover{background:#fff5e3!important;border-color:#eac47e!important;}
.st-key-sf_pagination :is(.st-key-sf_prev_page,.st-key-sf_next_page) button:disabled{background:#eae3d7!important;border:1px solid #eae3d7!important;color:#a39988!important;opacity:1!important;cursor:not-allowed;}
.st-key-sf_pagination :is(.st-key-sf_prev_page,.st-key-sf_next_page,[class*="st-key-sf_page_number_"]) button *{color:inherit!important;-webkit-text-fill-color:currentColor!important;text-shadow:none!important;filter:none!important;}
.st-key-sf_pagination button:focus-visible{outline:2px solid #a76c08!important;outline-offset:2px;}
@media(max-width:700px){.st-key-sf_pagination{justify-content:center!important;}.st-key-sf_pagination .tesph-product-page-summary{border:0;padding:0;}}
/* Table shell, header and export action follow the reference without changing columns. */
.st-key-sf_product_table{background:#fcf9f6!important;position:relative;isolation:isolate;border:1px solid #eee2d4!important;border-radius:14px!important;}
.st-key-sf_product_table [data-testid="stHorizontalBlock"]:has(.tesph-sf-product-heading):has(.st-key-sf_export_btn){background:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20700%2065%22%20preserveAspectRatio%3D%22none%22%3E%3Cpath%20d%3D%22M370%200H700V0C520%2070%20400%2065%20220%2065C350%2052%20416%2031%20450%200Z%22%20fill%3D%22%23fff2d7%22%20opacity%3D%22.63%22%2F%3E%3Cpath%20d%3D%22M550%200H630C543%2046%20480%2055%20400%2062C466%2045%20515%2025%20550%200Z%22%20fill%3D%22%23f9dda4%22%20opacity%3D%22.53%22%2F%3E%3C%2Fsvg%3E") top right/100% 100% no-repeat;min-height:58px;align-items:center!important;}
.st-key-sf_product_table .tesph-sf-product-heading{gap:12px!important;}
.st-key-sf_product_table .tesph-sf-product-heading-icon{color:#db9300!important;}
.st-key-sf_product_table .st-key-sf_export_btn button{background:#fffdf9!important;color:#b77908!important;border:1px solid #edd7b3!important;border-radius:8px!important;box-shadow:0 2px 5px rgba(153,97,17,.06)!important;text-shadow:none!important;}
.st-key-sf_product_table .st-key-sf_export_btn button *{color:inherit!important;-webkit-text-fill-color:currentColor!important;text-shadow:none!important;filter:none!important;}
.st-key-sf_product_table .tesph-sf-table-wrap{border:1px solid #eee1cd!important;border-radius:12px!important;background:#fdfaf7!important;}
.st-key-sf_product_table table.tesph-sf-table{background:#fdfaf7!important;}
.st-key-sf_product_table table.tesph-sf-table th{background:#fbf1df!important;color:#172237!important;font-weight:750!important;}
.st-key-sf_product_table table.tesph-sf-table td{padding:12px!important;border-bottom:1px solid #f1e9de!important;}
.st-key-sf_product_table .tesph-sf-prod-thumb{background:#fff5e4!important;border:1px solid #f1e3ca!important;border-radius:9px!important;}
.st-key-sf_product_table .tesph-sf-product-package-symbol{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23d68d00%22%20stroke-width%3D%221.7%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22m12%202%209%205-9%205-9-5%209-5ZM3%207v10l9%205%209-5V7M12%2012v10%22%2F%3E%3C%2Fsvg%3E")!important;}
/* Display-only identifiers and reliability badges, independent of global icon CSS. */
.tesph-sf-table .tesph-sf-item-code-badge {
    display:inline-flex; align-items:center; gap:4px; width:fit-content; max-width:100%;
    margin-top:4px; padding:3px 8px; border:0; border-radius:999px;
    background:#eaeaea; color:#526079; font-size:.72rem; line-height:1.25;
    font-weight:600; overflow-wrap:anywhere;
}
.tesph-sf-table .tesph-sf-item-code-badge > span {min-width:0; overflow-wrap:anywhere;}
.tesph-sf-table .tesph-sf-item-code-badge::before,
.tesph-sf-table .tesph-sf-rel-pill::before {
    content:""; display:block; flex:0 0 14px; width:14px; height:14px;
    background-position:center; background-size:contain; background-repeat:no-repeat;
}
.tesph-sf-table .tesph-sf-rel-pill {
    display:inline-flex; align-items:center; justify-content:center; gap:5px;
    box-sizing:border-box; min-width:74px; min-height:27px; padding:4px 9px;
    border-radius:999px; font-size:.78rem; line-height:1.2; font-weight:700;
    white-space:nowrap; font-variant-numeric:tabular-nums;
}
.tesph-sf-table .tesph-sf-rel-high {background:#dcf5df; color:#178526;}
.tesph-sf-table .tesph-sf-rel-med {background:#fceec8; color:#a66b04;}
.tesph-sf-table .tesph-sf-rel-low {background:#fbdcda; color:#c41b19;}
.tesph-sf-table .tesph-sf-rel-na {background:#edf0f3; color:#64748b;}
.tesph-sf-table .tesph-sf-item-code-badge::before { background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%2364748B%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M3%204h8l10%2010-7%207L3%2010V4Z%22%2F%3E%3Ccircle%20cx%3D%227.5%22%20cy%3D%228%22%20r%3D%221.1%22%2F%3E%3C%2Fsvg%3E"); }
.tesph-sf-table .tesph-sf-rel-high::before { background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%2315803D%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%229%22%2F%3E%3Cpath%20d%3D%22m8%2012%202.5%202.5%205.5-6%22%2F%3E%3C%2Fsvg%3E"); }
.tesph-sf-table .tesph-sf-rel-med::before {background-image:none;flex:0 0 7px;width:7px;height:7px;border-radius:50%;background:#cf9009;}
.tesph-sf-table .tesph-sf-rel-low::before { background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23B91C1C%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%229%22%2F%3E%3Cpath%20d%3D%22M12%207.5v5M12%2016h.01%22%2F%3E%3C%2Fsvg%3E"); }
.tesph-sf-table .tesph-sf-rel-na::before { background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%2364748B%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Ccircle%20cx%3D%2212%22%20cy%3D%2212%22%20r%3D%229%22%2F%3E%3Cpath%20d%3D%22M8%2012h8%22%2F%3E%3C%2Fsvg%3E"); }
/* Keep the form button surfaces/dimensions; remove shadows from white content only. */
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button,
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible),
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button *,
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible) * {
    color:#fff!important; -webkit-text-fill-color:#fff!important;
    text-shadow:none!important; filter:none!important;
}
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button *,
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button *::before,
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button *::after {box-shadow:none!important; text-shadow:none!important; filter:none!important;}
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button :is(svg,[data-testid="stIconMaterial"]) {color:#fff!important; text-shadow:none!important; filter:none!important;}
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button :is(svg,[data-testid="stIconMaterial"]) [stroke]:not([stroke="none"]),
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button svg[stroke]:not([stroke="none"]) {stroke:#fff!important;}
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button svg [fill]:not([fill="none"]),
.st-key-display_panel_sf [data-testid="stFormSubmitButton"] > button svg[fill]:not([fill="none"]) {fill:#fff!important;}
</style>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# CHART RENDERING COMPONENTS (SECTION D)
# ==============================================================================
def _render_daily_demand_chart(
    daily_df: pd.DataFrame,
    results: dict[str, object],
    selected_category: str,
    past_sales_df: pd.DataFrame | None = None,
) -> bool:
    """
    Render the gold area + line chart for Expected Demand for the Next 7 Days
    using real SKU/category daily forecast data.
    """
    if daily_df.empty:
        fallback_cat = ""  # Never substitute a different category for the selected SKU chart.
        if not fallback_cat:
            return False
        methods = available_methods(results, fallback_cat)
        method = st.session_state.get(METHOD_KEY, methods[0] if methods else "Moving Average")
        cat_data = _chart_data(results, fallback_cat, method)
        if cat_data.empty:
            return False

        chart_spec = {
            "mark": {"type": "line", "point": True, "strokeWidth": 2.6},
            "encoding": {
                "x": {
                    "field": "Time",
                    "type": "temporal",
                    "title": None,
                    "axis": {"format": "%b %d", "labelColor": "#64748B", "grid": False},
                },
                "y": {
                    "field": "Demand",
                    "type": "quantitative",
                    "title": None,
                    "axis": {"grid": True, "gridColor": "#F1ECE1", "labelColor": "#64748B", "format": ",.0f"},
                },
                "color": {
                    "field": "Series",
                    "type": "nominal",
                    "scale": {
                        "domain": ["Historical / Actual", f"Forecast ({method})"],
                        "range": ["#E8C266", "#D48E0C"],
                    },
                    "legend": None,
                },
                "strokeDash": {
                    "field": "Series",
                    "type": "nominal",
                    "scale": {
                        "domain": ["Historical / Actual", f"Forecast ({method})"],
                        "range": [[5, 4], [1, 0]],
                    },
                    "legend": None,
                },
                "tooltip": [
                    {"field": "Time", "type": "temporal", "title": "Date", "format": "%b %d, %Y"},
                    {"field": "Series", "type": "nominal"},
                    {"field": "Demand", "type": "quantitative", "title": "Units", "format": ",.2f"},
                ],
            },
            "height": 255,
            "background": "transparent",
            "config": {"view": {"stroke": None}},
        }
        st.vega_lite_chart(cat_data, chart_spec, width="stretch")
        return True

    chart_spec = {
        "layer": [
            {
                "mark": {
                    "type": "area",
                    "line": {"color": "#D48E0C", "strokeWidth": 2.8},
                    "color": {
                        "x1": 1,
                        "y1": 1,
                        "x2": 1,
                        "y2": 0,
                        "gradient": "linear",
                        "stops": [
                            {"offset": 0, "color": "rgba(244, 196, 78, 0.04)"},
                            {"offset": 1, "color": "rgba(232, 172, 30, 0.28)"},
                        ],
                    },
                },
                "encoding": {
                    "x": {
                        "field": "DateLabel",
                        "type": "ordinal",
                        "sort": list(daily_df["DateLabel"]),
                        "title": None,
                        "axis": {
                            "labelAngle": 0,
                            "labelColor": "#475569",
                            "labelFontSize": 11,
                            "labelFontWeight": 600,
                            "ticks": False,
                            "domainColor": "#E2E8F0",
                            "grid": False,
                        },
                    },
                    "y": {
                        "field": "Demand",
                        "type": "quantitative",
                        "title": None,
                        "scale": {"zero": True},
                        "axis": {
                            "grid": True,
                            "gridColor": "#F1ECE1",
                            "labelColor": "#475569",
                            "labelFontSize": 11,
                            "format": ",.0f",
                            "tickMinStep": 1,
                            "domain": False,
                            "ticks": False,
                        },
                    },
                    "tooltip": [
                        {"field": "DateLabel", "type": "ordinal", "title": "Date"},
                        {"field": "DayName", "type": "ordinal", "title": "Day"},
                        {
                            "field": "Demand",
                            "type": "quantitative",
                            "title": "Expected Demand (Units)",
                            "format": ",.2f",
                        },
                    ],
                },
            },
            {
                "mark": {
                    "type": "point",
                    "filled": True,
                    "size": 72,
                    "color": "#D48E0C",
                    "stroke": "#FFFFFF",
                    "strokeWidth": 1.5,
                },
                "encoding": {
                    "x": {
                        "field": "DateLabel",
                        "type": "ordinal",
                        "sort": list(daily_df["DateLabel"]),
                    },
                    "y": {"field": "Demand", "type": "quantitative"},
                    "tooltip": [
                        {"field": "DateLabel", "type": "ordinal", "title": "Date"},
                        {
                            "field": "Demand",
                            "type": "quantitative",
                            "title": "Expected Demand (Units)",
                            "format": ",.2f",
                        },
                    ],
                },
            },
        ],
        "height": 255,
        "padding": {"top": 10, "left": 4, "right": 10, "bottom": 4},
        "background": "transparent",
        "config": {"view": {"stroke": None}},
    }
    # Overlay genuine preceding-period sales only when matching records exist.
    # Both lines share seven display positions, but tooltip dates remain distinct.
    if isinstance(past_sales_df, pd.DataFrame) and not past_sales_df.empty:
        chart_data = daily_df.merge(past_sales_df, on=["DateLabel", "DayName"], how="left")
        chart_spec["layer"].append({
            "mark": {"type": "line", "color": "#F4CB72", "strokeWidth": 2.2,
                     "strokeDash": [7, 5], "point": {"filled": True, "size": 58}},
            "encoding": {
                "x": {"field": "DateLabel", "type": "ordinal", "sort": list(daily_df["DateLabel"])},
                "y": {"field": "PastSales", "type": "quantitative"},
                "tooltip": [
                    {"field": "PastSalesDate", "type": "nominal", "title": "Actual sales date"},
                    {"field": "PastSales", "type": "quantitative", "title": "Past Sales (Units)", "format": ",.2f"},
                ],
            },
        })
        st.vega_lite_chart(chart_data, chart_spec, width="stretch")
    else:
        st.vega_lite_chart(daily_df, chart_spec, width="stretch")
    return True


def _render_category_demand_empty_state() -> None:
    """Render only the category-demand empty state using a self-contained SVG."""
    from base64 import b64encode

    # Reusable vector artwork, embedded to avoid a missing runtime asset on Cloud.
    illustration_svg = r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 96" width="160" height="96">
  <defs>
    <linearGradient id="bars" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#F4D7A3"/>
      <stop offset="1" stop-color="#F5E1BC"/>
    </linearGradient>
    <linearGradient id="ground" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#EFCB91" stop-opacity=".35"/>
      <stop offset="1" stop-color="#F3D9AE" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="stroke" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#E4A938"/>
      <stop offset="1" stop-color="#E8B85D"/>
    </linearGradient>
  </defs>
  <path d="M1 86 Q30 66 79 69 Q130 69 159 86 L159 92 H1Z" fill="url(#ground)"/>
  <g fill="url(#bars)">
    <rect x="27" y="40" width="15" height="29" rx="4"/>
    <rect x="50" y="22" width="15" height="49" rx="4"/>
    <path d="M77 3 H84 Q88 3 88 7 V34 L73 39 V7 Q73 3 77 3Z"/>
  </g>
  <g stroke="url(#stroke)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">
    <path d="M71 46 99 37 127 46 127 79 99 89 71 79Z" fill="#FFFCF7"/>
    <path d="M71 46 99 37 127 46 99 55Z" fill="#FFF8E8"/>
    <path d="M89 40.2 114 48.2 106 51 81 42.9Z" fill="#F5D79A" stroke="none"/>
    <path d="M93 39 117 46.7" fill="none" stroke-width="1.5" opacity=".65"/>
    <path d="M71 46 99 55 127 46" fill="none"/>
    <path d="M93 53.1 93 62 99 64 99 55Z" fill="#F6DDA8" stroke-width="2.2"/>
  </g>
  <g fill="none" stroke="#E5A42D" stroke-width="2.7" stroke-linecap="round">
    <path d="M126 16 V23"/>
    <path d="M138 20 133 26"/>
    <path d="M136 32 H143"/>
  </g>
</svg>'''
    illustration_uri = "data:image/svg+xml;base64," + b64encode(
        illustration_svg.encode("utf-8")
    ).decode("ascii")

    st.html(f"""
    <style>
      .tesph-sf-category-empty {{
        box-sizing: border-box;
        width: 100%;
        min-width: 0;
        min-height: 320px;
        padding: 34px 16px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        background: #FBF8F5;
        border: 1px solid #E9DFD2;
        border-radius: 11px;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      }}
      .tesph-sf-category-empty > .tesph-sf-category-empty-art {{
        display: block;
        flex-shrink: 0;
        width: 196px;
        max-width: 100%;
        height: auto;
        aspect-ratio: 160 / 96;
        margin: 0 0 17px;
        object-fit: contain;
      }}
      .tesph-sf-category-empty > .tesph-sf-category-empty-title {{
        margin: 0 !important;
        padding: 0 !important;
        color: #162033 !important;
        font-size: 18px !important;
        line-height: 1.35 !important;
        font-weight: 750 !important;
        overflow-wrap: anywhere;
      }}
      .tesph-sf-category-empty > .tesph-sf-category-empty-copy {{
        margin: 6px 0 0 !important;
        padding: 0 !important;
        color: #64748B !important;
        font-size: 14px !important;
        font-weight: 400 !important;
        line-height: 1.45 !important;
        overflow-wrap: anywhere;
      }}
    </style>
    <div class="tesph-sf-category-empty">
      <img class="tesph-sf-category-empty-art" src="{illustration_uri}" alt="" aria-hidden="true" width="160" height="96">
      <h4 class="tesph-sf-category-empty-title">No expected demand to display</h4>
      <p class="tesph-sf-category-empty-copy">Try changing your filters or selecting different dates.</p>
    </div>
    """)


def _render_forecast_pagination(page: int, page_count: int, total: int, move_page) -> None:
    """Compact reference-style navigation using native Streamlit callbacks."""
    if page_count <= 5:
        numbers = list(range(1, page_count + 1))
    elif page <= 3:
        numbers = [1, 2, 3, 4, None, page_count]
    elif page >= page_count - 2:
        numbers = [1, None, *range(page_count - 3, page_count + 1)]
    else:
        numbers = [1, None, page - 1, page, page + 1, None, page_count]
    with st.container(key="sf_pagination", horizontal=True,
                      horizontal_alignment="distribute", vertical_alignment="center", gap="small"):
        st.button("Previous", icon=":material/chevron_left:", key="sf_prev_page",
                  disabled=page <= 1, on_click=move_page, args=(-1,), width="content")
        st.html(f'<div class="tesph-product-page-summary"><span class="tesph-sf-pagination-box" aria-hidden="true"></span>'
                f'<strong>Page {page} of {page_count}</strong><span aria-hidden="true">•</span><span>{total:,} products</span></div>')
        with st.container(key="sf_pagination_numbers", horizontal=True,
                          horizontal_alignment="center", vertical_alignment="center", gap=None):
            for number in numbers:
                if number is None:
                    st.html('<span class="tesph-sf-pagination-ellipsis" aria-hidden="true">…</span>')
                else:
                    st.button(str(number), key=f"sf_page_number_{number}",
                              type="primary" if number == page else "secondary",
                              on_click=move_page, args=(number - page,), width="content")
        st.button("Next ›", key="sf_next_page", disabled=page >= page_count,
                  on_click=move_page, args=(1,), width="content")


def _forecast_item_code_badge(row) -> str:
    """Display the existing verified public code, never an internal identity."""
    from utils.product_reference import identity_label
    label = identity_label(row)
    label = {
        "Item code unavailable": "Item Code N/A",
        "Item code not verified": "Item Code Not Verified",
    }.get(label, label)
    return f'<span class="tesph-sf-item-code-badge"><span>{escape(label)}</span></span>'


def _forecast_reliability_badge(value) -> str:
    """Keep the existing thresholds and missing-value semantics."""
    if pd.notna(value):
        score = float(value)
        level = "high" if score >= 80.0 else "med" if score >= 60.0 else "low"
        text = f"{score:.0f}%"
        description = {"high": "High", "med": "Moderate", "low": "Low"}[level] + " reliability"
    else:
        level, text, description = "na", "N/A", "Reliability unavailable"
    return (f'<span class="tesph-sf-rel-pill tesph-sf-rel-{level}" '
            f'aria-label="{description}: {text}" title="{description}">{text}</span>')


def _render_category_donut(
    cat_breakdown: pd.DataFrame,
    total_units: float,
) -> None:
    """
    Render the gold-toned donut chart with center total units and right-hand
    percentage breakdown matching the reference screenshot.
    """
    if cat_breakdown.empty or total_units <= 0:
        st.info("Category demand breakdown is unavailable for the active selection.")
        return

    gold_palette = ["#D48E0C", "#F4C44E", "#F9E29C", "#B87404", "#E5AA2B"]
    df_plot = cat_breakdown.copy().reset_index(drop=True)
    df_plot["Color"] = [gold_palette[i % len(gold_palette)] for i in range(len(df_plot))]

    donut_col, legend_col = st.columns([1.08, 1.0], gap="small")

    with donut_col:
        formatted_total = f"{total_units:,.0f}" if total_units >= 10 else f"{total_units:,.2f}"
        donut_spec = {
            "layer": [
                {
                    "mark": {
                        "type": "arc",
                        "innerRadius": 54,
                        "outerRadius": 84,
                        "stroke": "#FFFFFF",
                        "strokeWidth": 2.5,
                    },
                    "encoding": {
                        "theta": {"field": "Units", "type": "quantitative", "stack": True},
                        "color": {
                            "field": "Category",
                            "type": "nominal",
                            "scale": {
                                "domain": list(df_plot["Category"]),
                                "range": list(df_plot["Color"]),
                            },
                            "legend": None,
                        },
                        "order": {"field": "Units", "type": "quantitative", "sort": "descending"},
                        "tooltip": [
                            {"field": "Category", "type": "nominal"},
                            {"field": "Units", "type": "quantitative", "title": "Units", "format": ",.2f"},
                            {"field": "SharePct", "type": "quantitative", "title": "Share (%)", "format": ".1f"},
                        ],
                    },
                },
                {
                    "mark": {
                        "type": "text",
                        "align": "center",
                        "baseline": "middle",
                        "dy": -7,
                        "fontSize": 18,
                        "fontWeight": 800,
                        "color": "#162033",
                    },
                    "encoding": {"text": {"value": formatted_total}},
                },
                {
                    "mark": {
                        "type": "text",
                        "align": "center",
                        "baseline": "middle",
                        "dy": 12,
                        "fontSize": 12,
                        "fontWeight": 600,
                        "color": "#475569",
                    },
                    "encoding": {"text": {"value": "Units"}},
                },
            ],
            "height": 225,
            "padding": {"top": 4, "left": 0, "right": 0, "bottom": 4},
            "background": "transparent",
            "config": {"view": {"stroke": None}},
        }
        st.vega_lite_chart(df_plot, donut_spec, width="stretch")

    with legend_col:
        rows_html = ['<div class="tesph-sf-donut-legend">']
        for _, r in df_plot.iterrows():
            c_name = escape(str(r["Category"]))
            c_pct = f"{float(r['SharePct']):.1f}%"
            c_hex = str(r["Color"])
            rows_html.append(
                f'<div class="tesph-sf-donut-row">'
                f'  <span class="tesph-sf-donut-name" title="{c_name}">'
                f'    <span class="tesph-sf-legend-dot" style="background:{c_hex};"></span>'
                f'    <span>{c_name}</span>'
                f'  </span>'
                f'  <span class="tesph-sf-donut-pct">{c_pct}</span>'
                f'</div>'
            )
        rows_html.append("</div>")
        st.html("".join(rows_html))


# ==============================================================================
# PAGE INITIALIZATION & SHELL INTEGRATION (PRESERVED)
# ==============================================================================
guard_protected_page()
render_page_shell(
    "Sales Forecast",
    "Business Insights",
)
_inject_forecast_styles()

# ==============================================================================
# DATA AVAILABILITY & FORECAST GENERATION CHECKS (PRESERVED)
# ==============================================================================
data_ready = get_data_status() is DataStatus.DATA_READY
# Refresh stock authority before the validity check (a different session may
# have published a new stock snapshot while this page was open).
if data_ready and st.session_state.get("_runtime_authority_version") is not None:
    ensure_prescriptive_results_loaded()
if data_ready and not has_valid_forecast_for_active_dataset():
    with st.spinner("Preparing demand forecast..."):
        ensure_derived_outputs_for_active_dataset()
forecast_valid = data_ready and has_valid_forecast_for_active_dataset()
forecast_results = get_forecast_results() if forecast_valid else {}
eligible_cats = available_categories(forecast_results) if isinstance(forecast_results, dict) else []

# SECTION A — SALES FORECAST HEADER
# ==============================================================================
st.html(
    f"""
    <div class="tesph-sf-root">
      <div class="tesph-sf-hero">
        <div class="tesph-sf-hero-icon" aria-hidden="true">
          {icon_svg("trending_up", size=28, color="#FFFFFF")}
        </div>
        <div class="tesph-sf-hero-text">
          {page_eyebrow(__file__)}
          <h1 class="tesph-sf-hero-title">{coverage_title("Sales Forecast", "This page focuses on products from the 3 categories included in your sales forecast.", eligible_cats)}</h1>
          <p class="tesph-sf-hero-sub">
            Explore data-driven future demand projections and review saved inventory forecasts.
          </p>
        </div>
      </div>
    </div>
    """,
)

if not data_ready:
    empty_state(
        "Demand forecast unavailable",
        "Prepare and validate transaction data before generating demand forecasts.",
    )
    st.stop()

if not isinstance(forecast_results, dict) or not forecast_results:
    error_message = get_forecast_error_message()
    if error_message:
        info_message(f"Forecast unavailable: {error_message}")
    else:
        empty_state(
            "No forecast results",
            "Demand forecast results are not available for the active dataset.",
        )
    st.stop()

# ==============================================================================
# PREPARE BASELINE SKU FORECAST TABLE & METADATA FROM BACKEND
# ==============================================================================
def _compute_forecast_display_data(
    results: dict[str, object],
    tx_source: pd.DataFrame | None,
) -> tuple[pd.DataFrame, tuple[datetime, datetime] | None, dict[str, float], pd.Series]:
    tbl = pd.DataFrame()
    hor: tuple[datetime, datetime] | None = None
    if sku_forecast_table is not None:
        try:
            candidate_tbl = sku_forecast_table(results)
            if isinstance(candidate_tbl, pd.DataFrame):
                tbl = candidate_tbl.copy()
        except Exception:
            tbl = pd.DataFrame()
    if sku_forecast_horizon is not None and not tbl.empty:
        try:
            hor = sku_forecast_horizon(results, tbl)
        except Exception:
            hor = None

    # Historical product labels must not be enriched from future transaction rows.
    variation_source = tx_source
    if results.get("_historical_exploration") and isinstance(tx_source, pd.DataFrame):
        dates = pd.to_datetime(tx_source["order_date"], errors="coerce").dt.normalize()
        columns = [c for c in ("product_key", "standardized_variation_name", "Variation Name") if c in tx_source]
        variation_source = tx_source.loc[dates.le(pd.Timestamp(results["_historical_cutoff"])), columns]
    tbl = attach_verified_variation(tbl, variation_source, results.get("sku_mapping"))
    mapping = results.get("sku_mapping")
    if (
        isinstance(mapping, pd.DataFrame)
        and "SKU" in mapping.columns
        and "SKU" in tbl.columns
        and not tbl.empty
    ):
        extra_cols = [
            c for c in ("Seller SKU", "mapping_review_required", "match_status")
            if c in mapping.columns and c not in tbl.columns
        ]
        if extra_cols:
            meta_lookup = mapping[["SKU", *extra_cols]].dropna(subset=["SKU"]).drop_duplicates(subset=["SKU"])
            if not meta_lookup["SKU"].duplicated().any():
                tbl = tbl.merge(meta_lookup, on="SKU", how="left", validate="many_to_one")

    # A valid SKU table already has categories; the old fallback also built two
    # unused price maps over all raw transactions. Do not run it on the normal path.
    s_to_cat = {} if "Category" in tbl.columns else _build_sku_category_and_price_maps(results, None)[0]
    prices = historical_sku_prices(results, tx_source) if isinstance(tx_source, pd.DataFrame) else {}
    rel_map = _build_sku_reliability_map(results)

    if not tbl.empty:
        if "Category" not in tbl.columns:
            tbl["Category"] = [
                s_to_cat.get(str(row.get("SKU", "")).strip()) or "Uncategorized"
                for _, row in tbl.iterrows()
            ]
        else:
            tbl["Category"] = tbl["Category"].fillna("Uncategorized").astype(str)

        demand_col = next(
            (c for c in ("7-Day Projected Units", "Total Projected Units") if c in tbl.columns),
            None,
        )
        if demand_col:
            tbl["_DemandUnits"] = pd.to_numeric(tbl[demand_col], errors="coerce")
        else:
            tbl["_DemandUnits"] = pd.NA

        expected_sales_vals: list[float | None] = []
        reliability_vals: list[float | None] = []
        for _, row in tbl.iterrows():
            s_val = str(row.get("SKU", "")).strip()
            units = float(row["_DemandUnits"]) if pd.notna(row["_DemandUnits"]) else None
            unit_price = prices.get(s_val)
            if units is not None and unit_price is not None and unit_price >= 0:
                expected_sales_vals.append(units * unit_price)
            else:
                expected_sales_vals.append(None)
            reliability_vals.append(rel_map.get(s_val))
        tbl["_ExpectedSales"] = expected_sales_vals
        tbl["_ReliabilityPct"] = reliability_vals

    sel_status = _frame(results.get("selection_status"))
    cov_basis = sel_status.get("Training Calendar Coverage", pd.Series(dtype=object)).dropna().unique()
    return tbl, hor, prices, cov_basis


@st.cache_data(show_spinner=False, max_entries=2)
def _cached_forecast_display_data(
    cache_key: tuple,
    _results: dict[str, object],
    _tx_source: pd.DataFrame | None,
) -> tuple[pd.DataFrame, tuple[datetime, datetime] | None, dict[str, float], pd.Series]:
    return _compute_forecast_display_data(_results, _tx_source)


def _forecast_data_revision(tx_source):
    from utils.forecast_execution import forecast_data_revision
    if not isinstance(tx_source, pd.DataFrame):
        return "unavailable"
    key = (st.session_state.get("active_dataset_id"), id(tx_source))
    saved = st.session_state.get("_sf_input_revision")
    if saved is None or saved[0] != key:
        saved = (key, forecast_data_revision(tx_source))
        st.session_state["_sf_input_revision"] = saved
    return saved[1]


def _prepare_forecast_display_data(
    results: dict[str, object],
    tx_source: pd.DataFrame | None,
) -> tuple[pd.DataFrame, tuple[datetime, datetime] | None, dict[str, float], pd.Series]:
    ds_id = st.session_state.get("active_dataset_id")
    snap_id = st.session_state.get("inventory_snapshot_id")
    sel_status = _frame(results.get("selection_status"))
    cutoffs = sel_status.get("History Coverage End", pd.Series(dtype=object)).dropna().unique()
    cutoff_key = str(cutoffs[0]) if len(cutoffs) == 1 else ""
    fc_out = results.get("forecast_output")
    fc_shape = fc_out.shape if isinstance(fc_out, pd.DataFrame) else (0, 0)
    tx_len = len(tx_source) if isinstance(tx_source, pd.DataFrame) else 0
    if ds_id and fc_shape[0] > 0:
        is_hist = bool(results.get("_historical_exploration", False))
        from utils.recommendation_store import forecast_version
        cache_key = (str(st.session_state.get("authenticated_username") or ""), str(ds_id),
                     str(snap_id or ""), forecast_version(), tuple(available_categories(results)),
                     _forecast_data_revision(tx_source), cutoff_key, is_hist, fc_shape, tx_len)
        tbl, hor, prices, cov_basis = _cached_forecast_display_data(cache_key, results, tx_source)
        return tbl.copy(), hor, dict(prices), cov_basis
    return _compute_forecast_display_data(results, tx_source)


@st.cache_data(show_spinner=False, max_entries=2)
def _cached_supported_cutoff_bounds(
    cache_key: tuple,
    _tx: pd.DataFrame,
    official_cats: frozenset[str],
    max_cutoff: date | None,
) -> tuple[date | None, date | None]:
    from utils.historical_forecast_cache import supported_historical_cutoff_bounds

    return supported_historical_cutoff_bounds(_tx, official_cats, max_cutoff=max_cutoff)



def _prior_week_source(tx_source, forecast_horizon):
    """Retain only the preceding seven days and the columns needed by the chart."""
    if not isinstance(tx_source, pd.DataFrame) or not forecast_horizon:
        return pd.DataFrame()
    date_col = next((c for c in ("Date", "Order Date", "Order Creation Date", "Order Created Time",
        "Order Date/Time", "Transaction Date", "date", "order_date", "order_date_local", "created_at", "Time") if c in tx_source), None)
    if date_col is None:
        return pd.DataFrame()
    cols = [c for c in (date_col, "Quantity", "Quantity Sold", "Units Sold", "Sales Quantity",
        "Product Quantity", "Qty", "quantity", "qty", "Units", "Order Status", "product_key",
        "SKU", "Parent SKU", "sku") if c in tx_source]
    first = pd.Timestamp(forecast_horizon[0]).normalize()
    dates = pd.to_datetime(tx_source[date_col], errors="coerce").dt.normalize()
    return tx_source.loc[dates.ge(first-pd.Timedelta(days=7)) & dates.lt(first), cols].copy()


def _prepared_prior_week(tx_source, forecast_horizon, scope):
    key = (scope, forecast_horizon)
    saved = st.session_state.get("_sf_prior_week")
    if saved is None or saved[0] != key:
        saved = (key, _prior_week_source(tx_source, forecast_horizon))
        st.session_state["_sf_prior_week"] = saved
    return saved[1]


def _request_historical(tx_source, cutoff, categories, *, cached_only=False):
    from utils.historical_forecast_cache import get_historical_cutoff_forecast
    try:
        revision = _forecast_data_revision(tx_source)
        # A saved display forecast depends on sales, scope and methodology, not
        # refund outcomes. The first seed load additionally verifies the full
        # prescriptive input signature. Keep only the existing one active view.
        from utils.historical_forecast_cache import _HISTORICAL_IMPLEMENTATION
        from utils.recommendation_store import forecast_version
        owner = st.session_state.get("authenticated_username")
        dataset = st.session_state.get("active_dataset_id")
        key = ("assessment-seed", owner, dataset, revision, cutoff, tuple(sorted(categories)),
               st.session_state.get("inventory_snapshot_id"), forecast_version(), _HISTORICAL_IMPLEMENTATION)
        active = st.session_state.get("_sf_active_forecast_view")
        if active is not None and active[0] == key:
            return active[1]
        try:
            from utils.historical_assessment_ui import runtime_seed_inputs
            from utils.historical_assessment_seed import get_precomputed_forecast, SEED_DIR
            if (SEED_DIR / (cutoff.isoformat() + ".json.gz")).is_file():
                inputs = runtime_seed_inputs(tx_source, categories, revision=revision)
                seed = get_precomputed_forecast(cutoff, owner=owner, **inputs) if inputs else None
                if seed is not None:
                    st.session_state["_sf_active_forecast_view"] = (key, seed)
                    return seed
        except Exception:
            # A missing/corrupt seed or unavailable refund store must not block
            # the independent sales-only historical forecasting path.
            logging.getLogger(__name__).warning("Historical display seed unavailable; checking regular cache", exc_info=True)
        if cached_only:
            # Same scoped identity as the existing persistent forecast cache.
            # Read only; page navigation must not initiate a cold computation.
            import hashlib, json
            from utils.historical_forecast_cache import _load_db_cached
            category_key = json.dumps(sorted(categories), separators=(",", ":"))
            scoped = hashlib.sha256(json.dumps([str(owner or "offline"), str(dataset), revision,
                str(st.session_state.get("inventory_snapshot_id") or "")]).encode()).hexdigest()
            version = forecast_version() + ":" + _HISTORICAL_IMPLEMENTATION
            regular_key = (scoped, cutoff.isoformat(), version, category_key)
            if active is not None and active[0] == regular_key:
                return active[1]
            entry = _load_db_cached(scoped, cutoff.isoformat(), version + "|fixed_top3_v4=" + category_key, display_only=True)
            if entry and entry.get("status") == "ready":
                st.session_state["_sf_active_forecast_view"] = (regular_key, entry)
                return entry
            return {"status":"failed", "reason":"No compatible saved forecast for this assessment. Apply the date in Sales Forecast to calculate it.", "results":{}}
        return get_historical_cutoff_forecast(tx_source, cutoff,
            dataset_id=st.session_state.get("active_dataset_id"), official_categories=categories,
            display_only=True, dataset_revision=revision)
    except Exception:
        logging.getLogger(__name__).exception("Historical forecast request failed")
        return {"status": "failed", "reason": "The historical forecast could not be prepared. Try again or reset the filters.", "results": {}}


tx_data = get_prepared_transactions()
raw_sku_tbl, horizon, sku_to_price, coverage_basis = _prepare_forecast_display_data(forecast_results, tx_data)

selection_status = _frame(forecast_results.get("selection_status"))
cutoffs = selection_status.get("History Coverage End", pd.Series(dtype=object)).dropna().unique()
forecast_cutoff = saved_date(cutoffs[0]) if len(cutoffs) == 1 else None


@st.fragment
def _render_forecast_interactions():
    from utils.auth import is_authenticated
    from utils.historical_forecast_cache import supported_historical_cutoff_bounds
    from utils.recommendation_store import forecast_version
    if not is_authenticated():
        st.rerun(scope="app")
    try:
        changed = forecast_authority_changed()
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Forecast input authority check failed")
        st.error("The current dataset could not be checked. Please reload the page before using forecasts.")
        return
    if changed:
        st.rerun(scope="app")

    scope = (st.session_state.get("authenticated_username"), st.session_state.get("active_dataset_id"),
             st.session_state.get("inventory_snapshot_id"), forecast_version(), _forecast_data_revision(tx_data),
             tuple(eligible_cats), forecast_cutoff)
    if st.session_state.get("_sf_input_scope") != scope:
        for key in ("sf_active_historical_cutoff", "sf_pending_filter_updates", "_sf_active_forecast_view",
                    "_sf_prior_week", "sf_display_filters_identity", "_sf_failed_request", "_sf_shared_pending"):
            st.session_state.pop(key, None)
        st.session_state["_sf_input_scope"] = scope
    from utils.assessment_navigation import context_scope, publish, consume
    nav_scope = context_scope(scope[0],scope[1],scope[4],scope[5],scope[2])
    if st.session_state.pop("_sf_explicit_reset",False):
        publish(st.session_state,nav_scope,None,source="sf")
    shared_changed, shared_cutoff = consume(st.session_state,nav_scope,"sf")
    if shared_changed:
        st.session_state.pop("sf_pending_filter_updates",None)
        if shared_cutoff is None:
            st.session_state.pop("sf_active_historical_cutoff",None)
        else:
            st.session_state["sf_active_historical_cutoff"] = shared_cutoff
        st.session_state["_sf_shared_pending"] = True
    # Apply deferred filter/widget updates BEFORE filter_panel() instantiates widgets.
    _pending_sf = st.session_state.pop("sf_pending_filter_updates", None)
    if isinstance(_pending_sf, dict):
        if "display_filters" in _pending_sf:
            st.session_state["sf_display_filters"] = list(_pending_sf["display_filters"])
        for _wkey, _wval in (_pending_sf.get("widget_values") or {}).items():
            if _wkey == "sf_display_filters_3":
                st.session_state.pop(_wkey, None)
            else:
                st.session_state[_wkey] = _wval
        st.session_state.pop("sf_exact_product", None)
        st.session_state["sf_page"] = 1

    active_cutoff = st.session_state.get("sf_active_historical_cutoff") or forecast_cutoff
    is_historical_mode = st.session_state.get("sf_active_historical_cutoff") is not None

    # Official Top 3 category scope used for all historical cutoff exploration.
    _official_cats = frozenset(eligible_cats) if eligible_cats else frozenset()

    # Restrict historical cutoff selection to dates supported by individual product history.
    if isinstance(tx_data, pd.DataFrame) and st.session_state.get("active_dataset_id"):
        _min_supported, _max_supported = _cached_supported_cutoff_bounds(
            scope,
            tx_data,
            _official_cats,
            forecast_cutoff,
        )
    else:
        _min_supported, _max_supported = supported_historical_cutoff_bounds(
            tx_data if isinstance(tx_data, pd.DataFrame) else None,
            _official_cats,
            max_cutoff=forecast_cutoff,
        )
    if _min_supported is not None and _max_supported is not None:
        cutoff_bounds = (_min_supported, _max_supported)
    elif forecast_cutoff is not None:
        cutoff_bounds = (forecast_cutoff, forecast_cutoff)
    else:
        cutoff_bounds = ()

    active_results = forecast_results
    active_tx = tx_data
    active_cats = list(eligible_cats)
    active_tbl = raw_sku_tbl
    active_horizon = horizon
    active_prices = sku_to_price
    active_cov_basis = coverage_basis

    if is_historical_mode and isinstance(tx_data, pd.DataFrame):
        with st.spinner(f"Loading historical 7-day forecast as of {active_cutoff:%B %d, %Y}..."):
            hist_entry = _request_historical(tx_data, active_cutoff, _official_cats, cached_only=True)
        if hist_entry.get("status") == "ready":
            active_results = hist_entry.get("results") or {}
            active_tx = tx_data
            active_cats = available_categories(active_results)
            active_tbl, active_horizon, active_prices, active_cov_basis = _prepare_forecast_display_data(
                active_results, active_tx
            )
        else:
            # Do not present the baseline under a failed historical selection.
            st.warning(hist_entry.get("reason") or "The saved historical forecast is unavailable.")
            if st.button("Calculate this forecast", key="sf_recover_calculate"):
                recovered = _request_historical(tx_data,active_cutoff,_official_cats)
                if recovered.get("status") == "ready":
                    st.rerun()
                st.error(recovered.get("reason") or "Forecast unavailable.")
            if st.button("Reset to saved forecast", key="sf_recover_baseline"):
                publish(st.session_state,nav_scope,None,source="sf")
                st.session_state.pop("_sf_shared_pending",None)
                st.session_state.pop("sf_active_historical_cutoff", None)
                st.session_state.pop("sf_display_filters_identity", None)
                st.session_state.pop("_sf_active_forecast_view", None)
                st.rerun()
            return

    guidance = "These estimates are based on past sales. Check recent sales and actual stock before deciding what to order."
    guidance_details = ""
    if active_horizon:
        guidance_details += f"Saved forecast: {active_horizon[0]:%b %d, %Y}–{active_horizon[1]:%b %d, %Y}. "
        if pd.Timestamp(active_horizon[1]).normalize() < pd.Timestamp.today().normalize():
            guidance_details += "Historical estimate, not current demand. "
    if len(active_cov_basis) != 1 or active_cov_basis[0] != "Confirmed periods supplied":
        guidance_details += "Sales calendar coverage is unconfirmed; missing dates are treated as zero, not proof of no demand. "
    if not active_tbl.empty and active_tbl["_DemandUnits"].eq(0).all():
        guidance_details += "Zero predicted demand does not prove future sales will be zero. "
    if is_historical_mode:
        guidance_details += (
            f"Retrospective exploration as of {active_cutoff:%b %d, %Y}: anchored to the fixed Top 3 "
            f"categories ({', '.join(sorted(_official_cats))}) with product eligibility determined solely "
            "from sales through that cutoff, without a later stock snapshot. Official baseline forecasts remain unchanged."
        )
    else:
        guidance_details += "Inventory decisions use the full seven-day forecast."
    guidance_details += " Reliability scores require validated positive test sales; unavailable reliability is not zero percent."
    before_restock(guidance)
    period_bounds = (active_horizon[0].date(), active_horizon[1].date()) if active_horizon else None
    period_field = ("Forecast dates", "range", period_bounds, period_bounds) if period_bounds else ("Forecast dates", "select", "Unavailable", ("Unavailable",))
    base_period_bounds = (horizon[0].date(), horizon[1].date()) if horizon else None
    base_period_field = ("Forecast dates", "range", base_period_bounds, base_period_bounds) if base_period_bounds else ("Forecast dates", "select", "Unavailable", ("Unavailable",))
    baseline_identity_fields = [
        ("Historical cutoff date", "date", forecast_cutoff, cutoff_bounds),
        ("Category", "select", ALL_CATEGORIES_LABEL, (ALL_CATEGORIES_LABEL, *eligible_cats)),
        ("Product / Item Code search", "search", "", ()),
        base_period_field,
    ]
    shared_override = [active_cutoff, ALL_CATEGORIES_LABEL, "", period_bounds] if st.session_state.pop("_sf_shared_pending",False) and period_bounds else None
    cutoff, selected_category, search_query, selected_period = filter_panel(
        "sf",
        [
            ("Historical cutoff date", "date", forecast_cutoff, cutoff_bounds),
            ("Category", "select", ALL_CATEGORIES_LABEL, (ALL_CATEGORIES_LABEL, *active_cats)),
            ("Product / Item Code search", "search", "", ()),
            period_field,
        ],
        identity_fields=baseline_identity_fields, applied_override=shared_override,
    )

    if cutoff != active_cutoff:
        if cutoff is None:
            supports_date(cutoff, forecast_cutoff, "historical cutoff date")
            return
        if cutoff == forecast_cutoff:
            publish(st.session_state,nav_scope,None,source="sf")
            st.session_state.pop("sf_active_historical_cutoff", None)
            st.session_state.pop("_sf_active_forecast_view", None)
            if base_period_bounds:
                next_cat = selected_category if selected_category in (ALL_CATEGORIES_LABEL, *eligible_cats) else ALL_CATEGORIES_LABEL
                st.session_state["sf_pending_filter_updates"] = {
                    "display_filters": [forecast_cutoff, next_cat, search_query, base_period_bounds],
                    "widget_values": {
                        "sf_display_filters_0": forecast_cutoff,
                        "sf_display_filters_1": next_cat,
                        "sf_display_filters_2": search_query,
                        "sf_display_filters_3": base_period_bounds,
                    },
                }
            st.rerun()
        if not isinstance(tx_data, pd.DataFrame) or tx_data.empty:
            supports_date(cutoff, forecast_cutoff, "historical cutoff date")
            return
        attempt = (scope, cutoff, st.session_state.get("_sf_apply_sequence", 0))
        failure = st.session_state.get("_sf_failed_request")
        if failure and failure[0] == attempt:
            st.info(failure[1])
            return
        with st.spinner(f"Generating historical 7-day demand forecast as of {cutoff:%B %d, %Y}..."):
            hist_entry = _request_historical(tx_data, cutoff, _official_cats)
        if hist_entry.get("status") != "ready":
            reason = hist_entry.get("reason") or f"Historical cutoff {cutoff:%B %d, %Y} is unsupported."
            st.session_state["_sf_failed_request"] = (attempt, reason + " Select Apply Filters to retry or Reset.")
            if forecast_cutoff is not None:
                st.info(f"{reason} Saved results are available only for the historical cutoff date of {forecast_cutoff:%B %d, %Y}.")
            else:
                st.info(reason)
            return
        st.session_state.pop("_sf_failed_request", None)
        new_results = hist_entry.get("results") or {}
        new_cats = available_categories(new_results)
        new_tbl, new_horizon, _, _ = _prepare_forecast_display_data(new_results, tx_data)
        if new_horizon is None or not new_cats:
            if forecast_cutoff is not None:
                st.info(f"Historical forecast could not produce a valid seven-day horizon for {cutoff:%B %d, %Y}. Saved results are available only for the historical cutoff date of {forecast_cutoff:%B %d, %Y}.")
            else:
                st.info(f"Historical forecast could not produce a valid seven-day horizon for {cutoff:%B %d, %Y}.")
            return
        new_bounds = (new_horizon[0].date(), new_horizon[1].date())
        next_cat = selected_category if selected_category in (ALL_CATEGORIES_LABEL, *new_cats) else ALL_CATEGORIES_LABEL
        publish(st.session_state,nav_scope,cutoff,source="sf")
        st.session_state["sf_active_historical_cutoff"] = cutoff
        st.session_state["sf_pending_filter_updates"] = {
            "display_filters": [cutoff, next_cat, search_query, new_bounds],
            "widget_values": {
                "sf_display_filters_0": cutoff,
                "sf_display_filters_1": next_cat,
                "sf_display_filters_2": search_query,
                "sf_display_filters_3": new_bounds,
            },
        }
        st.rerun()

    if not active_cats:
        st.info("The approved forecast categories are unavailable for this dataset.")
        return
    if active_tbl.empty or active_horizon is None:
        st.info("No complete, valid seven-day saved product forecast is available. Check eligibility or regenerate using validated inputs.")
        return
    filtered_sku_tbl = display_rows(active_tbl, "Category", active_cats, selected_category, search_query)
    filtered_sku_tbl = exact_product_filter("sf", filtered_sku_tbl)
    if filtered_sku_tbl.empty:
        st.info("No saved product forecasts match the selected filters.")
        return

    display_horizon = tuple(pd.Timestamp(day) for day in selected_period)
    period_units = forecast_period_units(active_results, filtered_sku_tbl, *display_horizon)
    filtered_sku_tbl["_DemandUnits"] = filtered_sku_tbl["SKU"].map(period_units)
    filtered_sku_tbl["_ExpectedSales"] = filtered_sku_tbl["_DemandUnits"] * filtered_sku_tbl["SKU"].astype(str).map(active_prices)
    if filtered_sku_tbl["_DemandUnits"].isna().any():
        st.info("Selected forecast dates have incomplete saved demand values.")
        return

    st.html(f"""
    <section class="tesph-sf-reference-explainer" aria-label="Forecast overview">
      <div class="tesph-sf-reference-what">
        <h3><span>{icon_svg('eye', size=24, color='#C9820D')}</span>What You’ll See</h3>
        <div class="tesph-sf-reference-features">
          <div class="tesph-sf-reference-feature"><span>{icon_svg('trending_up', size=31, color='#D48A0B')}</span><div><strong>Predicted Demand</strong><p>Estimated number of items customers may buy.</p></div></div>
          <div class="tesph-sf-reference-feature"><span>{icon_svg('package', size=31, color='#D48A0B')}</span><div><strong>Expected Sales</strong><p>Projected total sales for each product.</p></div></div>
          <div class="tesph-sf-reference-feature"><span>{icon_svg('shopping_cart', size=31, color='#D48A0B')}</span><div><strong>Inventory Guide</strong><p>Helps you decide what and how much to stock.</p></div></div>
        </div>
      </div>
      <div class="tesph-sf-reference-included">
        <h3><span>{icon_svg('package', size=24, color='#C9820D')}</span>What’s Included?</h3>
        <div class="tesph-sf-reference-included-card"><span class="tesph-sf-reference-box">{icon_svg("package", size=36, color="#C9820D")}</span><div><strong>{len(filtered_sku_tbl):,} Products</strong><p>Products with eligible saved forecasts; reliability may be unavailable.</p></div><span class="tesph-sf-reference-check">{icon_svg("check", size=16, color="#FFFFFF")}</span></div>
      </div>
    </section>
    """)
    filtered_sku_tbl["_DemandUnits"] = pd.to_numeric(
        filtered_sku_tbl["_DemandUnits"], errors="coerce"
    )
    filtered_sku_tbl = filtered_sku_tbl.sort_values(
        "_DemandUnits", ascending=False, kind="stable"
    ).reset_index(drop=True)

    forecast_available = not filtered_sku_tbl.empty
    total_forecast_units = float(filtered_sku_tbl["_DemandUnits"].sum()) if forecast_available else 0.0

    if forecast_available:
        units_display = (
            f"{display_quantity(total_forecast_units)} units"
            if 0 < total_forecast_units < 0.005
            else f"{total_forecast_units:,.0f} units" if total_forecast_units >= 10
            else f"{total_forecast_units:,.2f} units"
        )
        units_sub_html = (
            '<span class="tesph-sf-badge-good">Saved predictions for selected dates</span>'
            if total_forecast_units > 0
            else '<span class="tesph-sf-badge-warn">No projected units for the selected forecast dates.</span>'
        )
    else:
        units_display = "Unavailable"
        units_sub_html = "<span>No matching forecast records</span>"

    if forecast_available and filtered_sku_tbl["_ExpectedSales"].notna().all():
        total_sales_php = float(filtered_sku_tbl["_ExpectedSales"].dropna().sum())
        sales_display = f"₱{total_sales_php:,.2f}"
        sales_sub_html = '<span class="tesph-sf-badge-good">Based on qualifying-sales revenue per unit</span>'
    else:
        sales_display = "Unavailable"
        sales_sub_html = "<span>Historical unit price unavailable.</span>"

    if forecast_available and total_forecast_units > 0:
        top_row = filtered_sku_tbl.iloc[0]
        top_prod_full = str(top_row.get("Product") or "Unnamed product")
        top_prod_units = float(top_row["_DemandUnits"])
        top_prod_units_str = (
            f"{display_quantity(top_prod_units)} units"
            if 0 < top_prod_units < 0.005
            else f"{top_prod_units:,.0f} units" if top_prod_units >= 10
            else f"{top_prod_units:,.2f} units"
        )
        top_prod_html = (
            f'<div class="tesph-sf-kpi-value-product" title="{escape(top_prod_full)}">'
            f'{escape(top_prod_full)}</div>'
            f'<div class="tesph-sf-kpi-value" style="font-size:1.35rem;">{escape(top_prod_units_str)}</div>'
        )
    elif forecast_available:
        top_prod_html = (
            '<div class="tesph-sf-kpi-value">No projected demand</div>'
            '<div class="tesph-sf-kpi-sub">0 units projected in this period.</div>'
        )
    else:
        top_prod_html = (
            '<div class="tesph-sf-kpi-value">Unavailable</div>'
            '<div class="tesph-sf-kpi-sub">Pending forecast evaluation</div>'
        )

    reliability_display = "Unavailable"
    reliability_sub_html = "<span>No validated reliability score available for the selected products.</span>"
    rel_values = pd.to_numeric(filtered_sku_tbl.get("_ReliabilityPct", pd.Series(dtype=float)), errors="coerce").dropna()
    if not rel_values.empty:
        reliability_display = f"{rel_values.mean():.0f}%"
        reliability_sub_html = f"<span>Selected-model MAPE score; {len(rel_values)}/{len(filtered_sku_tbl)} displayed products. Not a probability.</span>"

    # ==============================================================================
    # SECTION C — FOUR FORECAST SUMMARY CARDS
    # ==============================================================================
    st.html(
        f"""
        <div class="tesph-sf-root">
          <div class="tesph-sf-kpi-grid">
            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("shopping_cart", size=20, color="#ED6007")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Expected Demand</div>
                <div class="tesph-sf-kpi-value">{escape(units_display)}</div>
                <div class="tesph-sf-kpi-sub">{units_sub_html}</div>
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("wallet", size=20, color="#D48E0C")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Expected Sales</div>
                <div class="tesph-sf-kpi-value">{escape(sales_display)}</div>
                <div class="tesph-sf-kpi-sub">{sales_sub_html}</div>
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("package", size=20, color="#D48E0C")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Most In-Demand Product</div>
                {top_prod_html}
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("target", size=20, color="#0878CC")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Forecast Reliability</div>
                <div class="tesph-sf-kpi-value">{escape(reliability_display)}</div>
                <div class="tesph-sf-kpi-sub">{reliability_sub_html}</div>
              </div>
            </div>
          </div>
        </div>
        """,
    
    )

    # ==============================================================================
    # SECTION D — FORECAST CHARTS (LEFT 62% AREA/LINE | RIGHT 38% DONUT)
    # ==============================================================================
    horizon_display = (
        f"{display_horizon[0]:%b %d} – {display_horizon[1]:%b %d, %Y}"
    )
    chart_left_col, chart_right_col = st.columns([1.62, 1.0], gap="medium")

    with chart_left_col:
        with st.container(border=True, key="sf_chart_left"):
            daily_series_df = _extract_daily_sku_series(filtered_sku_tbl, display_horizon, active_results)
            past_sales_df = _past_sales_comparison(daily_series_df,
                _prepared_prior_week(active_tx, active_horizon, scope), filtered_sku_tbl,
                active_results.get("sku_mapping")) if display_horizon == active_horizon else pd.DataFrame()
            past_sales_legend = (
                '<span><span class="tesph-sf-legend-dot" style="background:#F4CB72;"></span>Sales from the Previous 7 Days</span>'
                if not past_sales_df.empty else ''
            )
            _is_past_horizon = pd.Timestamp(display_horizon[1]).normalize() < pd.Timestamp.today().normalize()
            _chart_title_prefix = "Historical Cutoff Forecast" if _is_past_horizon else "Expected Demand Forecast"
            _chart_sub_text = (
                "View the estimated daily demand for the selected historical cutoff dates."
                if _is_past_horizon
                else "View the estimated daily demand for the selected forecast dates."
            )
            st.html(
                f"""
                <div class="tesph-sf-chart-left-marker"></div>
                <div class="tesph-sf-card-header-row">
                  <div class="tesph-sf-card-title-group">
                    <span class="tesph-sf-card-title-icon">{icon_svg("bar_chart", size=27, color="#D99612")}</span>
                    <div>
                      <h3 class="tesph-sf-card-title" title="{escape(guidance_details.strip(), quote=True)}">{_chart_title_prefix} ({horizon_display})</h3>
                      <p class="tesph-sf-card-sub">{_chart_sub_text}</p>
                    </div>
                  </div>
                  <div class="tesph-sf-inline-legend">
                    <span><span class="tesph-sf-legend-dot" style="background:#D48E0C;"></span>Expected Demand</span>
                    {past_sales_legend}
                  </div>
                </div>
                """,
            )

            chart_rendered = _render_daily_demand_chart(
                daily_series_df,
                active_results,
                selected_category,
                past_sales_df,
            )
            if not chart_rendered:
                info_message(
                    "Daily forecast chart data is unavailable for the selected filters."
                )

    with chart_right_col:
        with st.container(border=True, key="sf_chart_right"):
            st.html(
                f"""
                <div class="tesph-sf-chart-right-marker"></div>
                <div class="tesph-sf-card-header-row">
                  <div class="tesph-sf-card-title-group">
                    <span class="tesph-sf-card-title-icon">{icon_svg("pie_chart", size=27, color="#D99612")}</span>
                    <div>
                      <h3 class="tesph-sf-card-title">Expected Demand by Category</h3>
                      <p class="tesph-sf-card-sub">See which product categories are expected to sell the most units.</p>
                    </div>
                  </div>
                </div>
                """,
            )

            if not filtered_sku_tbl.empty and total_forecast_units > 0:
                cat_grp = (
                    filtered_sku_tbl.groupby("Category", as_index=False)["_DemandUnits"]
                    .sum()
                    .rename(columns={"_DemandUnits": "Units"})
                    .sort_values("Units", ascending=False, kind="stable")
                )
                cat_grp["SharePct"] = (cat_grp["Units"] / total_forecast_units) * 100.0
                _render_category_donut(cat_grp, total_forecast_units)
            else:
                _render_category_demand_empty_state()

    # ==============================================================================
    # SECTION E — PRODUCT FORECAST TABLE & EXPORT REPORT
    # ==============================================================================
    with st.container(border=True, key="sf_product_table"):
        st.markdown('<div class="tesph-sf-table-marker"></div>', unsafe_allow_html=True)

        tbl_hdr_col, tbl_btn_col = st.columns([3, 1.25], gap="small", vertical_alignment="center")
        with tbl_hdr_col:
            # A single HTML block keeps the title, subtitle and icon together.
            st.html("""
            <div class="tesph-sf-product-heading">
              <span class="tesph-sf-product-heading-icon" aria-hidden="true"></span>
              <div class="tesph-sf-product-heading-copy">
                <h3>Product Forecast</h3>
                <p>Estimated demand and sales for each product during the selected dates.</p>
              </div>
            </div>
            """)

        export_df = pd.DataFrame()
        if not filtered_sku_tbl.empty:
            export_rows = []
            for idx, row in filtered_sku_tbl.iterrows():
                rel_num = row["_ReliabilityPct"]
                sales_num = row["_ExpectedSales"]
                export_rows.append(
                    {
                        "Rank": idx + 1,
                        "SKU": item_code(row.get("SKU"), verified=record_code_verified(row)),
                        "Product Reference": row.get("Product Reference", ""),
                        "mapping_review_required": row.get("mapping_review_required", False),
                        "match_status": row.get("match_status", ""),
                        "Product": row.get("Product", "Unnamed product"),
                        "Variation": row.get("Variation", ""),
                        "Category": row.get("Category", "Uncategorized"),
                        "Forecast Start": display_horizon[0].date().isoformat(),
                        "Forecast End": display_horizon[1].date().isoformat(),
                        "Expected Demand (Units)": float(row["_DemandUnits"]),
                        "Expected Sales (PHP)": round(float(sales_num), 2) if pd.notna(sales_num) else None,
                        "Reliability (%)": round(float(rel_num), 1) if pd.notna(rel_num) else None,
                    }
                )
            export_df = pd.DataFrame(export_rows)

        with tbl_btn_col:
            if not export_df.empty:
                csv_bytes = cached_public_csv(st.session_state,"sf",export_df)
                st.download_button(
                    label="Download Report",
                    icon=":material/download:",
                    data=csv_bytes,
                    file_name=f"tesph_sales_forecast_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    key="sf_export_btn",
                    width="stretch",
                    on_click="ignore",
                )
            else:
                st.button(
                    "Download Report",
                    icon=":material/download:",
                    disabled=True,
                    key="sf_export_btn",
                    width="stretch",
                )

        if sku_forecast_table is None or sku_forecast_horizon is None:
            info_message(
                "The product forecast table helper is unavailable in this project version."
            )
        elif filtered_sku_tbl.empty:
            info_message(
                "No product forecasts match your current category or search filters."
            )
        else:
            html_parts = [
                '<div class="tesph-sf-table-wrap" role="region" aria-label="Product forecast results" tabindex="0">',
                '<table class="tesph-sf-table">',
                "<thead><tr>",
                '<th class="center">Rank</th>',
                "<th>Product</th>",
                "<th>Category</th>",
                '<th class="num">Expected Units Sold</th>',
                '<th class="num">Expected Sales (₱)</th>',
                '<th class="center">Forecast Reliability</th>',
                "</tr></thead>",
                "<tbody>",
            ]

            package_icon = '<span class="tesph-sf-product-package-symbol"></span>'

            page_size = 50
            page_count = (len(filtered_sku_tbl) + page_size - 1) // page_size
            if not 1 <= st.session_state.get("sf_page", 1) <= page_count:
                st.session_state["sf_page"] = 1
            page = st.session_state.get("sf_page", 1)
            def move_page(delta):
                st.session_state["sf_page"] = st.session_state.get("sf_page", 1) + delta

            _render_forecast_pagination(page, page_count, len(filtered_sku_tbl), move_page)
            start_row = (page - 1) * page_size
            for idx, row in filtered_sku_tbl.iloc[start_row:start_row + page_size].iterrows():
                rank_num = idx + 1
                prod_name = escape(display_product(row))
                cat_name = escape(str(row.get("Category", "Uncategorized")))
                units_val = float(row["_DemandUnits"])
                units_fmt = display_quantity(units_val) if 0 < units_val < 0.005 else f"{units_val:,.0f}" if units_val >= 10 else f"{units_val:,.2f}"

                sales_val = row["_ExpectedSales"]
                if pd.notna(sales_val):
                    sales_fmt = f"₱{float(sales_val):,.2f}"
                else:
                    sales_fmt = "Unavailable"

                rel_badge = _forecast_reliability_badge(row["_ReliabilityPct"])
                sku_sub_html = _forecast_item_code_badge(row)

                html_parts.append(
                    f"<tr>"
                    f'  <td class="center tesph-sf-rank">{rank_num}</td>'
                    f'  <td>'
                    f'    <div class="tesph-sf-prod-cell">'
                    f'      <div class="tesph-sf-prod-thumb" aria-hidden="true">{package_icon}</div>'
                    f'      <div>'
                    f'        <div class="tesph-sf-prod-name">{prod_name}</div>'
                    f'        {sku_sub_html}'
                    f'      </div>'
                    f'    </div>'
                    f'  </td>'
                    f'  <td class="tesph-sf-cat-text">{cat_name}</td>'
                    f'  <td class="num tesph-sf-num-strong">{units_fmt}</td>'
                    f'  <td class="num tesph-sf-num-strong">{sales_fmt}</td>'
                    f'  <td class="center">{rel_badge}</td>'
                    f"</tr>"
                )

            html_parts.append("</tbody></table></div>")
            st.html("<style>.tesph-sf-table-wrap{max-height:540px;overflow:auto!important}.tesph-sf-table thead th{position:sticky;top:0;z-index:2;background:#faf2e4}</style>"+"".join(html_parts))


    if filtered_sku_tbl["_DemandUnits"].eq(0).all():
        st.caption("No sales are expected for the selected dates. These products may still sell in the future.")


@st.cache_data(show_spinner=False, max_entries=12)
def _cached_future_projection(
    cache_key: tuple,
    _transactions: pd.DataFrame,
    eligible_categories: tuple[str, ...],
    horizon_key: str,
    selected_model: str,
    anchor_mode: str,
    category_filter: str,
    search_query: str,
    today_iso: str,
):
    from utils.future_forecast_projection import build_future_forecast_projection

    return build_future_forecast_projection(
        _transactions,
        eligible_categories,
        horizon_key=horizon_key,
        selected_model=selected_model,
        anchor_mode=anchor_mode,
        category_filter=category_filter,
        search_query=search_query,
        today=date.fromisoformat(today_iso),
    )


def _format_future_units(val: float) -> str:
    if pd.isna(val):
        return "0"
    val = float(val)
    if 0 < val < 0.005:
        return display_quantity(val)
    if val >= 10:
        return f"{val:,.0f}"
    return f"{val:,.2f}"


def _trend_pill_html(trend: str, trend_pct: float) -> str:
    if trend == "Growing":
        cls = "tesph-sf-rel-high"
        arrow = "↗"
    elif trend in ("Declining", "Slowing"):
        cls = "tesph-sf-rel-med"
        arrow = "↘"
    else:
        cls = "tesph-sf-rel-na"
        arrow = "→"
    pct_txt = f" ({trend_pct:+.0f}%)" if pd.notna(trend_pct) and abs(float(trend_pct)) < 999 else ""
    return f'<span class="tesph-sf-rel-pill {cls}">{arrow} {escape(trend)}{escape(pct_txt)}</span>'


def _render_future_continuity_chart(
    bundle,
    *,
    overlay_models: bool = False,
) -> None:
    """Render continuous Historical -> Gap Bridge -> Future Forecast chart with 80% band."""
    df = bundle.chart_series.copy()
    if df.empty:
        info_message("No historical or projected time-series observations available to chart.")
        return

    df["Time"] = pd.to_datetime(df["Time"]).dt.strftime("%Y-%m-%d")
    df["RangeLabel"] = [
        f"{_format_future_units(lo)} – {_format_future_units(hi)} units"
        for lo, hi in zip(df["Low"], df["High"])
    ]
    x_order = list(dict.fromkeys(df["PeriodLabel"].tolist()))

    hist_df = df.loc[df["Segment"].eq("Historical Actual")].copy()
    bridge_df = df.loc[df["Segment"].eq("Unobserved Gap Bridge")].copy()
    future_df = df.loc[df["Segment"].eq("Future Forecast")].copy()

    # Connect segment transitions cleanly so there are no broken visual gaps on the line.
    bridge_line_df = bridge_df.copy()
    if not bridge_line_df.empty and not hist_df.empty:
        anchor = hist_df.iloc[[-1]].copy()
        anchor["Segment"] = "Unobserved Gap Bridge"
        bridge_line_df = pd.concat([anchor, bridge_line_df], ignore_index=True)

    future_line_df = future_df.copy()
    if not future_line_df.empty:
        if not bridge_df.empty:
            anchor = bridge_df.iloc[[-1]].copy()
            anchor["Segment"] = "Future Forecast"
            future_line_df = pd.concat([anchor, future_line_df], ignore_index=True)
        elif not hist_df.empty and not bundle.metadata.get("daily_calendar_shifted", False):
            anchor = hist_df.iloc[[-1]].copy()
            anchor["Segment"] = "Future Forecast"
            future_line_df = pd.concat([anchor, future_line_df], ignore_index=True)

    band_df = pd.concat(
        [d for d in (bridge_df, future_df) if not d.empty],
        ignore_index=True,
    )

    x_axis_cfg = {
        "labelAngle": -28 if len(x_order) > 10 else 0,
        "labelColor": "#475569",
        "labelFontSize": 10.5,
        "labelFontWeight": 600,
        "labelOverlap": "greedy",
        "ticks": False,
        "domainColor": "#E2E8F0",
        "grid": False,
    }
    y_axis_cfg = {
        "grid": True,
        "gridColor": "#F1ECE1",
        "labelColor": "#475569",
        "labelFontSize": 11,
        "format": ",.0f",
        "tickMinStep": 1,
        "domain": False,
        "ticks": False,
    }

    layers: list[dict[str, object]] = []

    # Layer 1: Shaded 80% empirical prediction interval band
    if not band_df.empty:
        layers.append(
            {
                "data": {"values": band_df.to_dict("records")},
                "mark": {"type": "area", "color": "#F4C44E", "opacity": 0.24},
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order, "title": None, "axis": x_axis_cfg},
                    "y": {"field": "Low", "type": "quantitative", "title": None, "scale": {"zero": True}, "axis": y_axis_cfg},
                    "y2": {"field": "High"},
                    "tooltip": [
                        {"field": "PeriodLabel", "type": "ordinal", "title": "Period"},
                        {"field": "Segment", "type": "nominal", "title": "Stage"},
                        {"field": "Demand", "type": "quantitative", "title": "Expected Units", "format": ",.1f"},
                        {"field": "RangeLabel", "type": "nominal", "title": "80% Prediction Range"},
                    ],
                },
            }
        )

    # Layer 2: Vertical forecast boundary rules
    if not hist_df.empty:
        last_hist_label = str(hist_df["PeriodLabel"].iloc[-1])
        layers.append(
            {
                "data": {"values": [{"PeriodLabel": last_hist_label, "Note": "Last Observed Data"}]},
                "mark": {"type": "rule", "color": "#64748B", "strokeDash": [4, 4], "strokeWidth": 1.4},
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                },
            }
        )
    if not future_df.empty and not bridge_df.empty:
        first_fut_label = str(future_df["PeriodLabel"].iloc[0])
        layers.append(
            {
                "data": {"values": [{"PeriodLabel": first_fut_label, "Note": "Future Forecast Start"}]},
                "mark": {"type": "rule", "color": "#D48E0C", "strokeDash": [3, 3], "strokeWidth": 1.6},
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                },
            }
        )

    # Layer 3: Historical actual line & points
    if not hist_df.empty:
        layers.append(
            {
                "data": {"values": hist_df.to_dict("records")},
                "mark": {
                    "type": "line",
                    "color": "#1E3A5F",
                    "strokeWidth": 2.4,
                    "point": {"filled": True, "size": 46, "color": "#1E3A5F"},
                },
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order, "title": None, "axis": x_axis_cfg},
                    "y": {"field": "Demand", "type": "quantitative", "title": None, "scale": {"zero": True}, "axis": y_axis_cfg},
                    "tooltip": [
                        {"field": "PeriodLabel", "type": "ordinal", "title": "Period"},
                        {"field": "Segment", "type": "nominal", "title": "Series"},
                        {"field": "Demand", "type": "quantitative", "title": "Actual Units", "format": ",.1f"},
                        {"field": "ProjectedSales", "type": "quantitative", "title": "Est. Sales (₱)", "format": ",.2f"},
                    ],
                },
            }
        )

    # Layer 4: Unobserved gap bridge line (muted dotted slate)
    if not bridge_line_df.empty:
        layers.append(
            {
                "data": {"values": bridge_line_df.to_dict("records")},
                "mark": {
                    "type": "line",
                    "color": "#94A3B8",
                    "strokeWidth": 2.0,
                    "strokeDash": [4, 4],
                    "point": {"filled": True, "size": 36, "color": "#94A3B8"},
                },
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                    "y": {"field": "Demand", "type": "quantitative"},
                    "tooltip": [
                        {"field": "PeriodLabel", "type": "ordinal", "title": "Period"},
                        {"field": "Segment", "type": "nominal", "title": "Stage"},
                        {"field": "Model", "type": "nominal", "title": "Model"},
                        {"field": "Demand", "type": "quantitative", "title": "Bridged Units", "format": ",.1f"},
                        {"field": "RangeLabel", "type": "nominal", "title": "80% Range"},
                    ],
                },
            }
        )

    # Layer 5: Optional comparison overlay across all TA-approved models
    if overlay_models and isinstance(bundle.all_model_series, pd.DataFrame) and not bundle.all_model_series.empty:
        comp_df = bundle.all_model_series.copy()
        comp_df["Time"] = pd.to_datetime(comp_df["Time"]).dt.strftime("%Y-%m-%d")
        layers.append(
            {
                "data": {"values": comp_df.to_dict("records")},
                "mark": {"type": "line", "strokeWidth": 1.6, "strokeDash": [2, 2], "opacity": 0.72},
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                    "y": {"field": "Demand", "type": "quantitative"},
                    "color": {
                        "field": "Model",
                        "type": "nominal",
                        "scale": {"range": ["#0EA5E9", "#10B981", "#8B5CF6", "#F97316", "#EC4899"]},
                        "legend": {"orient": "bottom", "title": "Candidate Models", "labelFontSize": 10},
                    },
                    "tooltip": [
                        {"field": "PeriodLabel", "type": "ordinal", "title": "Period"},
                        {"field": "Model", "type": "nominal", "title": "Candidate Model"},
                        {"field": "Demand", "type": "quantitative", "title": "Predicted Units", "format": ",.1f"},
                    ],
                },
            }
        )

    # Layer 6: Active future forecast line & highlighted points (bold dashed gold)
    if not future_line_df.empty:
        layers.append(
            {
                "data": {"values": future_line_df.to_dict("records")},
                "mark": {
                    "type": "line",
                    "color": "#D48E0C",
                    "strokeWidth": 3.0,
                    "strokeDash": [7, 4],
                },
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                    "y": {"field": "Demand", "type": "quantitative"},
                },
            }
        )
        layers.append(
            {
                "data": {"values": future_df.to_dict("records")},
                "mark": {
                    "type": "point",
                    "filled": True,
                    "size": 82,
                    "color": "#D48E0C",
                    "stroke": "#FFFFFF",
                    "strokeWidth": 1.8,
                },
                "encoding": {
                    "x": {"field": "PeriodLabel", "type": "ordinal", "sort": x_order},
                    "y": {"field": "Demand", "type": "quantitative"},
                    "tooltip": [
                        {"field": "PeriodLabel", "type": "ordinal", "title": "Future Period"},
                        {"field": "Model", "type": "nominal", "title": "Model"},
                        {"field": "Demand", "type": "quantitative", "title": "Predicted Units", "format": ",.1f"},
                        {"field": "RangeLabel", "type": "nominal", "title": "80% Prediction Range"},
                        {"field": "ProjectedSales", "type": "quantitative", "title": "Projected Sales (₱)", "format": ",.2f"},
                    ],
                },
            }
        )

    chart_spec = {
        "layer": layers,
        "height": 290,
        "padding": {"top": 12, "left": 6, "right": 12, "bottom": 6},
        "background": "transparent",
        "config": {"view": {"stroke": None}},
    }
    st.vega_lite_chart(df, chart_spec, width="stretch")


@st.fragment
def _render_future_forecast_tab(
    results: dict[str, object],
    transactions: pd.DataFrame | None,
    eligible_categories: list[str],
) -> None:
    """Interactive Future Demand Forecast view built on TA-approved models."""
    from utils.future_forecast_projection import (
        AUTO_MODEL_LABEL,
        HORIZON_CONFIG,
        MODEL_CHOICES,
    )

    if not eligible_categories:
        st.info("Approved forecast categories are unavailable for future projections.")
        return
    if not isinstance(transactions, pd.DataFrame) or transactions.empty or not {"order_date", "final_category", "Quantity"}.issubset(transactions.columns):
        st.info("Upload or restore complete transaction history to generate multi-period future demand projections.")
        return

    st.html("""
    <style>
    .st-key-sf_future_controls {
        background: linear-gradient(125deg, #FFFDFB, #FCF8F4) !important;
        border: 1px solid #E9DDC5 !important;
        border-radius: 15px !important;
        padding: 0.95rem 1.15rem 1.05rem !important;
        margin-bottom: 0.95rem !important;
    }
    .tesph-sf-future-banner {
        display: flex; align-items: flex-start; gap: 14px;
        padding: 13px 18px; margin: 0 0 14px;
        border: 1px solid #E8D5B5; border-radius: 14px;
        background: linear-gradient(105deg, #FFF9EE 0%, #FFFDF9 68%, #FFF1D6 100%);
        color: #1A2234; font-size: 0.85rem; line-height: 1.48;
    }
    .tesph-sf-future-banner strong { color: #162033; }
    .tesph-sf-future-pill {
        display: inline-flex; align-items: center; padding: 2px 9px;
        border-radius: 999px; background: #FEF3C7; color: #92400E;
        font-weight: 750; font-size: 0.74rem; margin-right: 6px;
        vertical-align: middle;
    }
    .tesph-sf-legend-band {
        display: inline-block; width: 14px; height: 9px; border-radius: 2px;
        background: rgba(244, 196, 78, 0.36); border: 1px solid #E4A938;
        margin-right: 5px; vertical-align: middle;
    }
    </style>
    """)

    horizon_keys = list(HORIZON_CONFIG.keys())
    horizon_labels = {k: str(v["label"]) for k, v in HORIZON_CONFIG.items()}
    anchor_choices = ("upcoming", "post_export")
    anchor_labels = {
        "upcoming": "Upcoming Future Dates",
        "post_export": "Immediately After Export",
    }
    category_choices = ["All Eligible Categories", *eligible_categories]

    with st.container(border=True, key="sf_future_controls"):
        st.markdown("**:material/auto_graph: Future Forecast Controls**")
        c1, c2, c3, c4, c5 = st.columns([1.05, 1.45, 1.2, 1.25, 1.25], gap="small")
        with c1:
            horizon_key = st.selectbox(
                "Forecast Horizon",
                horizon_keys,
                index=1,  # Default: Next 6 Months
                format_func=lambda k: horizon_labels[k],
                key="sf_future_horizon",
            )
        with c2:
            model_choice = st.selectbox(
                "Forecasting Model",
                list(MODEL_CHOICES),
                index=0,
                key="sf_future_model",
            )
        with c3:
            cat_choice = st.selectbox(
                "Forecast Category",
                category_choices,
                index=0,
                key="sf_future_category",
            )
        with c4:
            anchor_mode = st.selectbox(
                "Projection Anchor",
                list(anchor_choices),
                index=0,
                format_func=lambda k: anchor_labels[k],
                key="sf_future_anchor",
            )
        with c5:
            future_search = st.text_input(
                "Search Future Products",
                key="sf_future_search",
                placeholder="Product name or item code",
            )

    today_iso = date.today().isoformat()
    cache_key = (
        str(st.session_state.get("active_dataset_id") or ""),
        _forecast_data_revision(transactions),
        tuple(eligible_categories),
        horizon_key,
        model_choice,
        anchor_mode,
        cat_choice,
        future_search.strip().casefold(),
        today_iso,
    )
    bundle = _cached_future_projection(
        cache_key,
        transactions,
        tuple(eligible_categories),
        horizon_key,
        model_choice,
        anchor_mode,
        cat_choice,
        future_search,
        today_iso,
    )

    if bundle.status != "ready":
        st.info(bundle.reason or "Future demand forecast is unavailable for the active dataset.")
        return

    meta = bundle.metadata
    cat_df = bundle.category_summary
    prod_df = bundle.product_projections

    if bundle.frequency == "M":
        future_window_txt = f"{meta['future_start']:%b %Y} – {meta['future_end']:%b %Y}"
        hist_window_txt = f"{meta['history_start']:%b %Y} – {meta['history_end']:%b %Y} ({meta['history_periods']} complete months)"
    else:
        future_window_txt = f"{meta['future_start']:%b %d, %Y} – {meta['future_end']:%b %d, %Y}"
        hist_window_txt = f"{meta['history_start']:%b %d, %Y} – {meta['history_end']:%b %d, %Y}"

    win_models_unique = list(dict.fromkeys(meta.get("winning_models", {}).values()))
    active_model_txt = (
        win_models_unique[0]
        if len(win_models_unique) == 1
        else ", ".join(win_models_unique)
    )
    notes = []
    if meta.get("excluded_partial_month"):
        notes.append(f"Incomplete month ({meta['excluded_partial_month']}) excluded from monthly training.")
    if meta.get("has_gap_bridge"):
        notes.append(
            f"Unobserved export gap ({meta['gap_steps']} {'months' if bundle.frequency == 'M' else 'days'}) "
            "bridged continuously (dotted gray) to project upcoming future dates."
        )
    elif meta.get("daily_calendar_shifted"):
        notes.append(
            f"Latest recorded sales ended {meta['export_end_date']:%b %d, %Y}; upcoming daily projections "
            "carry forward the active-period daily baseline with day-of-week seasonality."
        )
    extra_note_html = (" " + escape(" ".join(notes))) if notes else ""

    st.html(
        f"""
        <div class="tesph-sf-future-banner">
          <div>
            <span class="tesph-sf-future-pill">PREDICTIVE OUTLOOK</span>
            <strong>Future Forecast Window: {escape(future_window_txt)} ({escape(bundle.horizon_label)})</strong>
            &nbsp;·&nbsp; Trained on historical qualifying sales <strong>{escape(hist_window_txt)}</strong>
            &nbsp;·&nbsp; Active Model: <strong>{escape(active_model_txt)}</strong>.{extra_note_html}
          </div>
        </div>
        """
    )

    # KPI values (reflect product search if applied, else full active category scope)
    search_active = bool(future_search.strip())
    if search_active and not prod_df.empty:
        total_units = float(prod_df["ProjectedUnits"].sum())
        total_low = float(prod_df["LowUnits"].sum())
        total_high = float(prod_df["HighUnits"].sum())
        total_sales = float(prod_df["ProjectedSales"].sum())
        prior_units = float(prod_df["HistoricalAvgUnits"].sum())
    elif search_active and prod_df.empty:
        total_units = total_low = total_high = total_sales = prior_units = 0.0
    else:
        total_units = float(cat_df["FutureUnits"].sum())
        total_low = float(cat_df["LowUnits"].sum())
        total_high = float(cat_df["HighUnits"].sum())
        total_sales = float(cat_df["FutureSales"].sum())
        prior_units = float(cat_df["PriorUnits"].sum())

    delta_pct = ((total_units - prior_units) / prior_units) * 100.0 if prior_units > 0 else float("nan")
    if pd.notna(delta_pct):
        delta_cls = "tesph-sf-badge-good" if delta_pct >= 0 else "tesph-sf-badge-warn"
        delta_arrow = "↗" if delta_pct >= 0 else "↘"
        units_sub = (
            f'<span class="{delta_cls}">{delta_arrow} {delta_pct:+.1f}% vs. prior {escape(bundle.horizon_label.lower().replace("next ", ""))}</span>'
            f'<span>· 80% range: {_format_future_units(total_low)}–{_format_future_units(total_high)}</span>'
        )
    else:
        units_sub = f'<span>80% range: {_format_future_units(total_low)} – {_format_future_units(total_high)} units</span>'

    if not prod_df.empty:
        top_p = prod_df.iloc[0]
        top_label = str(top_p["Product"]) + (f" ({top_p['Variation']})" if str(top_p["Variation"]).strip() else "")
        top_html = (
            f'<div class="tesph-sf-kpi-value-product" title="{escape(top_label)}">{escape(top_label)}</div>'
            f'<div class="tesph-sf-kpi-value" style="font-size:1.35rem;">{_format_future_units(float(top_p["ProjectedUnits"]))} units</div>'
            f'<div class="tesph-sf-kpi-sub"><span>{escape(str(top_p["Category"]))} · ₱{float(top_p["ProjectedSales"]):,.2f}</span></div>'
        )
    else:
        top_html = '<div class="tesph-sf-kpi-value">No matches</div><div class="tesph-sf-kpi-sub">Adjust search filters.</div>'

    rel_series = pd.to_numeric(cat_df["ReliabilityPct"], errors="coerce").dropna()
    mape_series = pd.to_numeric(cat_df["MAPE"], errors="coerce").dropna()
    if not rel_series.empty:
        rel_disp = f"{float(rel_series.mean()):.0f}%"
        mape_txt = f"Avg MAPE: {float(mape_series.mean()):.1f}%" if not mape_series.empty else "Rolling validation"
        rel_sub = f'<span class="tesph-sf-badge-good">{escape(active_model_txt)}</span><span>· {escape(mape_txt)}</span>'
    else:
        rel_disp = "N/A"
        rel_sub = "<span>Validation accuracy unavailable</span>"

    st.html(
        f"""
        <div class="tesph-sf-root">
          <div class="tesph-sf-kpi-grid">
            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("shopping_cart", size=20, color="#ED6007")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Projected Future Demand</div>
                <div class="tesph-sf-kpi-value">{_format_future_units(total_units)} units</div>
                <div class="tesph-sf-kpi-sub">{units_sub}</div>
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("wallet", size=20, color="#D48E0C")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Projected Future Sales</div>
                <div class="tesph-sf-kpi-value">₱{total_sales:,.2f}</div>
                <div class="tesph-sf-kpi-sub"><span class="tesph-sf-badge-good">Based on verified qualifying revenue/unit</span></div>
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("package", size=20, color="#D48E0C")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Top Projected Product</div>
                {top_html}
              </div>
            </div>

            <div class="tesph-sf-kpi-card">
              <div class="tesph-sf-kpi-icon-circle" aria-hidden="true">
                {icon_svg("target", size=20, color="#0878CC")}
              </div>
              <div class="tesph-sf-kpi-body">
                <div class="tesph-sf-kpi-label">Model Validation Accuracy</div>
                <div class="tesph-sf-kpi-value">{escape(rel_disp)}</div>
                <div class="tesph-sf-kpi-sub">{rel_sub}</div>
              </div>
            </div>
          </div>
        </div>
        """
    )

    # Charts Row: Left 62% Continuity Trajectory | Right 38% Category Future Share Donut
    f_left, f_right = st.columns([1.62, 1.0], gap="medium")
    with f_left:
        with st.container(border=True, key="sf_future_chart_left"):
            bridge_legend = (
                '<span><span class="tesph-sf-legend-dot" style="background:#94A3B8;"></span>Gap Bridge</span>'
                if meta.get("has_gap_bridge")
                else ""
            )
            st.html(
                f"""
                <div class="tesph-sf-chart-left-marker"></div>
                <div class="tesph-sf-card-header-row">
                  <div class="tesph-sf-card-title-group">
                    <span class="tesph-sf-card-title-icon">{icon_svg("bar_chart", size=27, color="#D99612")}</span>
                    <div>
                      <h3 class="tesph-sf-card-title">Future Demand Forecast ({escape(future_window_txt)})</h3>
                      <p class="tesph-sf-card-sub">Historical sales trajectory transitioning into predicted future demand with 80% uncertainty range.</p>
                    </div>
                  </div>
                  <div class="tesph-sf-inline-legend">
                    <span><span class="tesph-sf-legend-dot" style="background:#1E3A5F;"></span>Historical Actual</span>
                    {bridge_legend}
                    <span><span class="tesph-sf-legend-dot" style="background:#D48E0C;"></span>Future Forecast</span>
                    <span><span class="tesph-sf-legend-band"></span>80% Range</span>
                  </div>
                </div>
                """
            )
            overlay_all = st.checkbox(
                "Compare all TA-approved models on chart",
                value=False,
                key="sf_future_compare_models",
            )
            _render_future_continuity_chart(bundle, overlay_models=overlay_all)

    with f_right:
        with st.container(border=True, key="sf_future_chart_right"):
            st.html(
                f"""
                <div class="tesph-sf-chart-right-marker"></div>
                <div class="tesph-sf-card-header-row">
                  <div class="tesph-sf-card-title-group">
                    <span class="tesph-sf-card-title-icon">{icon_svg("pie_chart", size=27, color="#D99612")}</span>
                    <div>
                      <h3 class="tesph-sf-card-title">Projected Future Demand by Category</h3>
                      <p class="tesph-sf-card-sub">Expected share of predicted future units across eligible categories ({escape(bundle.horizon_label)}).</p>
                    </div>
                  </div>
                </div>
                """
            )
            donut_src = cat_df.rename(columns={"FutureUnits": "Units"})[["Category", "Units", "SharePct"]]
            cat_total_u = float(donut_src["Units"].sum()) if not donut_src.empty else 0.0
            if not donut_src.empty and cat_total_u > 0:
                _render_category_donut(donut_src, cat_total_u)
            else:
                _render_category_demand_empty_state()

    # Model Validation & Accuracy Comparison (Transparent HTML Table — avoids colliding with Tab 2 st.dataframe tests)
    with st.expander("Model Validation & Accuracy Comparison (Rolling Out-of-Sample Backtest)", expanded=False):
        val_df = bundle.model_validation
        if val_df.empty:
            st.info("Validation metrics are unavailable for this selection.")
        else:
            val_rows_html = [
                '<div class="tesph-sf-table-wrap"><table class="tesph-sf-table"><thead><tr>',
                "<th>Category</th><th>Forecasting Model</th><th>Parameters</th>",
                '<th class="num">MAE</th><th class="num">RMSE</th><th class="num">Adj. MAPE</th>',
                '<th class="num">R²</th><th class="center">Reliability</th><th class="center">Status</th>',
                "</tr></thead><tbody>",
            ]
            for _, vrow in val_df.iterrows():
                r2_txt = f"{float(vrow['R2']):.3f}" if pd.notna(vrow["R2"]) else "N/A"
                mape_txt = f"{float(vrow['MAPE']):.1f}%" if pd.notna(vrow["MAPE"]) else "N/A"
                rel_pill = _forecast_reliability_badge(vrow["ReliabilityPct"])
                status_pill = (
                    '<span class="tesph-sf-rel-pill tesph-sf-rel-high">Selected Best</span>'
                    if bool(vrow["Selected"])
                    else '<span class="tesph-sf-rel-pill tesph-sf-rel-na">Candidate</span>'
                )
                val_rows_html.append(
                    f"<tr>"
                    f'<td class="tesph-sf-cat-text">{escape(str(vrow["Category"]))}</td>'
                    f'<td class="tesph-sf-prod-name">{escape(str(vrow["Model"]))}</td>'
                    f'<td class="tesph-sf-cat-text">{escape(str(vrow["ParamSummary"]))}</td>'
                    f'<td class="num">{float(vrow["MAE"]):,.2f}</td>'
                    f'<td class="num">{float(vrow["RMSE"]):,.2f}</td>'
                    f'<td class="num">{mape_txt}</td>'
                    f'<td class="num">{r2_txt}</td>'
                    f'<td class="center">{rel_pill}</td>'
                    f'<td class="center">{status_pill}</td>'
                    f"</tr>"
                )
            val_rows_html.append("</tbody></table></div>")
            st.html("".join(val_rows_html))
            st.caption(
                "Each candidate model is evaluated on rolling out-of-sample historical periods using prior data only. "
                "Lower MAE, RMSE, and Adjusted MAPE indicate stronger historical fit; the 80% prediction band scales empirically from validation RMSE."
            )

    # Product-Level Future Forecast Table & Export
    with st.container(border=True, key="sf_future_product_table"):
        st.markdown('<div class="tesph-sf-table-marker"></div>', unsafe_allow_html=True)
        fh_col, fb_col = st.columns([3, 1.25], gap="small", vertical_alignment="center")
        with fh_col:
            st.html(
                f"""
                <div class="tesph-sf-product-heading">
                  <span class="tesph-sf-product-heading-icon" aria-hidden="true"></span>
                  <div class="tesph-sf-product-heading-copy">
                    <h3>Product Future Forecast ({escape(future_window_txt)})</h3>
                    <p>Predicted future units, 80% expected range, projected revenue, and momentum trend for each active product.</p>
                  </div>
                </div>
                """
            )
        with fb_col:
            if not prod_df.empty:
                fut_export = pd.DataFrame(
                    {
                        "Rank": range(1, len(prod_df) + 1),
                        "Item Code": prod_df["ItemCode"],
                        "Product": prod_df["Product"],
                        "Variation": prod_df["Variation"],
                        "Category": prod_df["Category"],
                        "Forecast Start": meta["future_start"].isoformat(),
                        "Forecast End": meta["future_end"].isoformat(),
                        "Horizon": bundle.horizon_label,
                        "Historical Pace (Units)": prod_df["HistoricalAvgUnits"].round(2),
                        "Projected Future Units": prod_df["ProjectedUnits"].round(2),
                        "80% Low Units": prod_df["LowUnits"].round(2),
                        "80% High Units": prod_df["HighUnits"].round(2),
                        "Projected Sales (PHP)": prod_df["ProjectedSales"].round(2),
                        "Trend": prod_df["Trend"],
                        "Model": prod_df["Model"],
                    }
                )
                st.download_button(
                    label="Download Future Forecast",
                    icon=":material/download:",
                    data=fut_export.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"tesph_future_forecast_{bundle.horizon_key}_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    key="sf_future_export_btn",
                    width="stretch",
                    on_click="ignore",
                )
            else:
                st.button(
                    "Download Future Forecast",
                    icon=":material/download:",
                    disabled=True,
                    key="sf_future_export_btn",
                    width="stretch",
                )

        if prod_df.empty:
            info_message("No future product projections match your current category or search filters.")
        else:
            f_page_size = 50
            f_page_count = max(1, (len(prod_df) + f_page_size - 1) // f_page_size)
            if not 1 <= st.session_state.get("sf_future_page", 1) <= f_page_count:
                st.session_state["sf_future_page"] = 1
            f_page = st.session_state.get("sf_future_page", 1)

            def _move_future_page(delta: int) -> None:
                st.session_state["sf_future_page"] = max(
                    1, min(f_page_count, st.session_state.get("sf_future_page", 1) + delta)
                )

            with st.container(
                key="sf_future_pagination",
                horizontal=True,
                horizontal_alignment="distribute",
                vertical_alignment="center",
                gap="small",
            ):
                st.button(
                    "Previous",
                    icon=":material/chevron_left:",
                    key="sf_future_prev_page",
                    disabled=f_page <= 1,
                    on_click=_move_future_page,
                    args=(-1,),
                    width="content",
                )
                st.html(
                    f'<div class="tesph-product-page-summary"><span class="tesph-sf-pagination-box" aria-hidden="true"></span>'
                    f'<strong>Page {f_page} of {f_page_count}</strong><span aria-hidden="true">•</span>'
                    f'<span>{len(prod_df):,} projected products</span></div>'
                )
                st.button(
                    "Next ›",
                    key="sf_future_next_page",
                    disabled=f_page >= f_page_count,
                    on_click=_move_future_page,
                    args=(1,),
                    width="content",
                )

            package_icon = '<span class="tesph-sf-product-package-symbol"></span>'
            f_html = [
                '<div class="tesph-sf-table-wrap" role="region" aria-label="Product future forecast results" tabindex="0">',
                '<table class="tesph-sf-table"><thead><tr>',
                '<th class="center">Rank</th>',
                "<th>Product</th>",
                "<th>Category</th>",
                '<th class="num">Historical Pace</th>',
                '<th class="num">Projected Units</th>',
                '<th class="num">80% Range</th>',
                '<th class="num">Projected Sales (₱)</th>',
                '<th class="center">Momentum</th>',
                "</tr></thead><tbody>",
            ]
            f_start = (f_page - 1) * f_page_size
            for row_idx, prow in prod_df.iloc[f_start : f_start + f_page_size].iterrows():
                rank_n = row_idx + 1
                p_title = str(prow["Product"]) + (
                    f" — {prow['Variation']}" if str(prow["Variation"]).strip() else ""
                )
                code_lbl = str(prow["ItemCode"])
                code_badge = f'<span class="tesph-sf-item-code-badge"><span>{escape(code_lbl)}</span></span>'
                hist_txt = _format_future_units(float(prow["HistoricalAvgUnits"]))
                proj_txt = _format_future_units(float(prow["ProjectedUnits"]))
                range_txt = f"{_format_future_units(float(prow['LowUnits']))} – {_format_future_units(float(prow['HighUnits']))}"
                sales_txt = f"₱{float(prow['ProjectedSales']):,.2f}"
                trend_html = _trend_pill_html(str(prow["Trend"]), prow["TrendPct"])
                f_html.append(
                    f"<tr>"
                    f'  <td class="center tesph-sf-rank">{rank_n}</td>'
                    f"  <td>"
                    f'    <div class="tesph-sf-prod-cell">'
                    f'      <div class="tesph-sf-prod-thumb" aria-hidden="true">{package_icon}</div>'
                    f"      <div>"
                    f'        <div class="tesph-sf-prod-name">{escape(p_title)}</div>'
                    f"        {code_badge}"
                    f"      </div>"
                    f"    </div>"
                    f"  </td>"
                    f'  <td class="tesph-sf-cat-text">{escape(str(prow["Category"]))}</td>'
                    f'  <td class="num">{hist_txt}</td>'
                    f'  <td class="num tesph-sf-num-strong">{proj_txt}</td>'
                    f'  <td class="num">{range_txt}</td>'
                    f'  <td class="num tesph-sf-num-strong">{sales_txt}</td>'
                    f'  <td class="center">{trend_html}</td>'
                    f"</tr>"
                )
            f_html.append("</tbody></table></div>")
            st.html(
                "<style>.tesph-sf-table-wrap{max-height:540px;overflow:auto!important}"
                ".tesph-sf-table thead th{position:sticky;top:0;z-index:2;background:#faf2e4}</style>"
                + "".join(f_html)
            )


_tab_future, _tab_saved = st.tabs([
    ":material/auto_graph: Future Demand Forecast",
    ":material/history: Saved 7-Day Baseline & Historical Cutoff",
])
with _tab_future:
    _render_future_forecast_tab(forecast_results, tx_data, eligible_cats)
with _tab_saved:
    _render_forecast_interactions()

if os.getenv("TESPH_LOCAL_REVIEW_MODE") == "synthetic":
    local_scenario_id = os.getenv("TESPH_LOCAL_SCENARIO_ID", "")
    if (re.fullmatch(r"[a-f0-9-]{36}", local_scenario_id)
            and st.session_state.get("active_dataset_id") == f"synthetic-{local_scenario_id}"):
        scenario_holdout = Path(__file__).resolve().parents[1] / ".artifacts" / "ta_stock_scenarios" / local_scenario_id
        render_local_scenario_holdout(scenario_holdout / "synthetic_holdout.csv")
