"""Conservative, source-backed sales extraction for Shopee order lines."""

from __future__ import annotations

import pandas as pd
import numpy as np

SALES_RULE_VERSION = "completed-received-exact-provisional-v3"
# Project-requested review policy. Technical Adviser confirmation is pending.
SALES_STATUSES = ("completed", "order received")
NON_SALE_STATUSES = ("delivered", "cancelled", "shipping", "to ship")
OPEN_RETURN_DEADLINE = "order received, but buyer can raise return/refund until"


def recognized_sales_status(status: pd.Series) -> pd.Series:
    """Identify the exact statuses permitted by the active review policy."""
    normalized = status.astype("string").str.strip().str.casefold()
    return normalized.isin(SALES_STATUSES)


def completed_sales_quantity(status: pd.Series, quantity: pd.Series, dates: pd.Series) -> pd.Series:
    """Recorded units sold per source line, aligned to the original index."""
    completed = recognized_sales_status(status)
    valid = completed & dates.notna() & quantity.gt(0) & np.isfinite(quantity)
    return quantity.where(valid.fillna(False), 0.0).astype(float)


def sales_line_facts(transactions: pd.DataFrame) -> pd.DataFrame:
    """Classify each canonical line, keeping exclusions available for reconciliation."""
    required = {"Order Status", "Quantity"}
    missing = sorted(required.difference(transactions.columns))
    date_column = "order_date" if "order_date" in transactions else "Order Creation Date"
    if date_column not in transactions:
        missing.append("Order Creation Date/order_date")
    if missing:
        raise ValueError("Sales processing requires: " + ", ".join(missing))

    quantity = pd.to_numeric(transactions["Quantity"], errors="coerce")
    dates = pd.to_datetime(transactions[date_column], errors="coerce")
    actual = completed_sales_quantity(transactions["Order Status"], quantity, dates)
    status = transactions["Order Status"].astype("string").str.strip().str.casefold()
    valid_quantity = (np.isfinite(quantity) & quantity.gt(0)).fillna(False)
    invalid_values = dates.isna() | ~valid_quantity
    non_sale = status.isin(NON_SALE_STATUSES)
    deadline = status.str.startswith(OPEN_RETURN_DEADLINE, na=False)
    decision = pd.Series("Unresolved: unrecognized or missing status", index=transactions.index)
    decision.loc[non_sale] = "Excluded: non-sale status"
    decision.loc[deadline] = "Excluded: open return/refund deadline"
    decision.loc[recognized_sales_status(status) & invalid_values] = "Excluded: invalid date or quantity"
    decision.loc[actual.gt(0)] = "Included"
    return pd.DataFrame({
        "Actual Sales Quantity": actual,
        "Sales Date": dates.dt.date,
        "Sales Decision": decision,
    })


def build_processed_sales_table(
    transactions: pd.DataFrame, *, facts: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Project the qualifying lines without filling source SKU references."""
    if facts is None:
        facts = sales_line_facts(transactions)
    mask = facts["Actual Sales Quantity"].gt(0)
    result = transactions.loc[mask].copy()
    result["Actual Sales Quantity"] = facts.loc[mask, "Actual Sales Quantity"]
    result["Sales Date"] = facts.loc[mask, "Sales Date"]
    result["Sales Status"] = result["Order Status"]
    return result.reset_index(drop=True)
