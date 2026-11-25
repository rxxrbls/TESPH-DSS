
"""Prepare existing restock recommendation data for Product Details."""

import pandas as pd

from methodology_config import FORECAST_HORIZON


def _text(value, default="Unavailable"):
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except (TypeError, ValueError):
        return default

    result = str(value).strip()
    return result if result else default


def _number(value):
    if value is None:
        return None
    try:
        result = pd.to_numeric(value, errors="coerce")
        return None if pd.isna(result) else float(result)
    except (TypeError, ValueError):
        return None


def prepare_product_details(record):
    """Use the exact recommendation row selected by the user."""

    if isinstance(record, pd.Series):
        record = record.to_dict()

    stock = _number(record.get("Current Stock"))
    demand = _number(record.get("Forecast Demand"))

    recent_sales = _number(record.get("Recent Sales"))
    if recent_sales is None:
        recent_sales = _number(record.get("Sales Velocity"))

    return {
        "product": _text(record.get("Product")),
        "sku": _text(record.get("SKU")),
        "category": _text(
            record.get("Category", record.get("Product Category"))
        ),
        "current_stock": stock,
        "expected_demand": demand,
        "forecast_days": FORECAST_HORIZON,
        "recent_sales": recent_sales,
        "recent_sales_unit": (
            "Source-defined sales metric"
            if recent_sales is not None
            else None
        ),
        "stock_out_risk": _text(record.get("Stock-Out Risk")),
        "recommendation": _text(record.get("Recommendation")),
        "recommendation_priority": _text(
            record.get("Recommendation Priority")
        ),
        "recommended_quantity": _number(
            record.get("Recommended Qty")
        ),
    }
