"""Shared approved category-selection contract for restricted analytics.

Descriptive analytics deliberately does not use this module. Forecasting and
prescriptive analytics use one category eligibility result calculated from the
complete validated transaction history for the active dataset.
"""

from __future__ import annotations

import pandas as pd

from analytics_calculations import (exclude_incomplete_latest_month, REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN)
from forecasting_calculations import (
    evaluate_category_eligibility,
    prepare_forecasting_dataset,
)
from methodology_config import (
    CATEGORY_ASSESSMENT_WINDOW,
    DEMAND_CONTRIBUTION_WEIGHT,
    FORECAST_DEMAND_DEFINITION,
    MINIMUM_COMPLETENESS,
    MINIMUM_CONSISTENCY,
    MINIMUM_HISTORY_PERIODS,
    REVENUE_CONTRIBUTION_WEIGHT,
)


def build_category_eligibility(
    transactions: pd.DataFrame,
    *,
    coverage_end: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Return the existing approved Top 3 eligibility calculation.

    The calculation intentionally starts with every validated category. The
    returned table is the sole scope authority for restricted analytics; it
    does not modify the transaction data used by descriptive analytics.
    """

    columns = [c for c in (*REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN) if c in transactions]
    history = prepare_forecasting_dataset(
        exclude_incomplete_latest_month(transactions.loc[:, columns], coverage_end=coverage_end),
        frequency="M",
        demand_definition=FORECAST_DEMAND_DEFINITION,
    )
    return evaluate_category_eligibility(
        history,
        assessment_window=CATEGORY_ASSESSMENT_WINDOW,
        minimum_history_periods=MINIMUM_HISTORY_PERIODS,
        minimum_completeness=MINIMUM_COMPLETENESS,
        minimum_consistency=MINIMUM_CONSISTENCY,
        demand_contribution_weight=DEMAND_CONTRIBUTION_WEIGHT,
        revenue_contribution_weight=REVENUE_CONTRIBUTION_WEIGHT,
    )


def selected_categories(eligibility: pd.DataFrame | None) -> set[str]:
    """Return selected category identifiers, including valid zero-to-three cases."""

    if not isinstance(eligibility, pd.DataFrame) or not {
        "Category", "Selected"
    }.issubset(eligibility.columns):
        return set()
    selected = eligibility.loc[eligibility["Selected"].eq(True), "Category"]
    return set(selected.dropna().astype(str))


def scope_notice(eligibility: pd.DataFrame | None) -> str:
    """Plain-language UI copy for the active restricted-analysis scope."""

    categories = sorted(selected_categories(eligibility))
    if not categories:
        return (
            "No category currently meets the approved Top 3 eligibility rules. "
            "Descriptive sales analysis still includes all categories."
        )
    noun = "category" if len(categories) == 1 else "categories"
    return (
        "Forecasts, inventory risk assessments, product prioritization, and "
        "replenishment recommendations are restricted to the automatically "
        f"selected eligible {noun}: {', '.join(categories)}. "
        "Descriptive sales analysis still includes all categories."
    )
