"""Presentation of authoritative SKU backtests; never substitute missing scores."""

import numpy as np
import pandas as pd
import streamlit as st


def format_metric(value) -> str:
    if pd.isna(value):
        return "N/A"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if not np.isfinite(number):
        return "N/A"
    if number == 0:
        return "0.00"
    return f"{number:.4e}" if abs(number) < 0.005 else f"{number:.4f}"


def accuracy_table(metrics: pd.DataFrame, best: pd.DataFrame, detail: pd.DataFrame) -> pd.DataFrame:
    """One row per SKU/method, with no averaging of unrelated SKU scores."""
    result = metrics.copy()
    for column in ("MAE", "RMSE", "MAPE", "Raw MAPE", "R2"):
        if column not in result:
            result[column] = np.nan
        result[column] = result[column].map(format_metric)
    adjusted = ("MAPE Status" in result and result["MAPE Status"].str.startswith("Adjusted", na=False).all())
    result = result.rename(columns={"MAPE": "Adjusted MAPE (%)" if adjusted else "MAPE (%)", "Raw MAPE": "Raw MAPE (%)", "R2": "R²"})
    winners = set(zip(best.get("SKU", []), best.get("Method", [])))
    reasons, statuses = [], []
    for _, row in result.iterrows():
        sku, method = row.get("SKU"), row.get("Method")
        statuses.append("Selected" if (sku, method) in winners else "Not selected" if winners else "Selection unavailable")
        observations = detail.loc[detail["SKU"].eq(sku) & detail["Method"].eq(method)] if {"SKU", "Method", "Actual"}.issubset(detail.columns) else pd.DataFrame()
        if row["R²"] != "N/A":
            reasons.append("Defined")
        elif observations.empty:
            reasons.append("N/A: validation unavailable")
        elif len(observations) < 2:
            reasons.append("N/A: fewer than two observations")
        elif observations["Actual"].nunique() == 1:
            reasons.append("N/A: constant actual demand")
        else:
            reasons.append("N/A: missing or invalid score")
    result["R² Status"] = reasons
    result["Selection"] = statuses
    return result


def render_forecast_accuracy(results: dict) -> None:
    st.markdown(
        '<div style="margin:0 0 .4rem; color:#22201D; '
        'font-size:.95rem; font-weight:700; line-height:1.3;">'
        'Forecast Method Accuracy'
        '</div>',
        unsafe_allow_html=True,
    )
    st.caption("Lower MAE / RMSE / MAPE and higher R² are better. Scores compare held-out actual demand with predictions, separately for each SKU. Small nonzero scores use scientific notation; N/A never means zero.")
    metrics = results.get("validation_metrics", pd.DataFrame())
    if metrics.empty:
        st.info("Validation metrics are unavailable. No accuracy score can be reported.")
        return
    detail = results.get("validation_detail", pd.DataFrame())
    best = results.get("best_methods", pd.DataFrame())
    table = accuracy_table(metrics, best, detail)
    st.dataframe(table, hide_index=True)
    st.download_button("Download full-precision validation metrics", metrics.to_csv(index=False), "validation_metrics.csv", "text/csv", on_click="ignore")

    # Keep the accuracy table tied to the operational eligibility population.
    # A selected method alone does not tell a reader how many mapped SKUs were
    # actually evaluated or why another SKU was not eligible.  This summary is
    # descriptive only: it neither promotes excluded items nor invents scores.
    eligibility = results.get("eligibility", pd.DataFrame())
    if isinstance(eligibility, pd.DataFrame) and not eligibility.empty:
        eligible = eligibility.get("Eligible", pd.Series(False, index=eligibility.index))
        eligible = eligible.fillna(False).astype(bool)
        mapped = eligibility.get("SKU", pd.Series(pd.NA, index=eligibility.index)).notna()
        evaluated_skus = int(table.get("SKU", pd.Series(dtype="object")).nunique())
        st.markdown(
            "**Active Mapped SKUs Evaluated:** "
            f"{evaluated_skus:,}; eligible mapped SKUs: {int((eligible & mapped).sum()):,}; "
            f"excluded or not yet eligible: {int((~eligible).sum()):,}."
        )
    if not detail.empty and "Actual" in detail and detail["Actual"].eq(0).all():
        st.warning("Every actual demand observation in this validation window is zero. Zero or near-zero errors describe this no-demand window; they do not establish accuracy during active sales. R² and raw MAPE are undefined for these observations.")
    elif not detail.empty and {"SKU", "Actual"}.issubset(detail.columns):
        sku_zero_mask = detail.groupby("SKU", sort=False)["Actual"].apply(lambda s: bool(s.eq(0).all()))
        zero_sku_count = int(sku_zero_mask.sum())
        total_sku_count = int(len(sku_zero_mask))
        if zero_sku_count > 0:
            active_sku_count = total_sku_count - zero_sku_count
            st.info(
                f"Holdout Demand Note: {zero_sku_count:,} of {total_sku_count:,} evaluated SKUs had 0 actual demand "
                f"across the rolling 14-day holdout validation window (dormant recent sales period), resulting in "
                f"`0.00` MAE/RMSE/Adjusted MAPE and `N/A: constant actual demand` for R². "
                f"The remaining {active_sku_count:,} SKUs had active holdout demand and non-zero validation errors."
            )
