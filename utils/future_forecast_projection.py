"""Forward-looking future demand projection engine for the Sales Forecast page.

Uses the TA-approved forecasting kernels in ``forecasting_calculations.py``
(Moving Average, Exponential Smoothing, Linear Regression, and multiplicative
Seasonal Index Adjustment) with rolling out-of-sample validation and empirical
prediction intervals.

Design guarantees:
- Pure Python / Pandas / NumPy (no Streamlit state mutation).
- Never modifies official saved 7-day ``forecast_results`` or downstream
  Inventory Risk / Restock / MCA bundles.
- Strict adherence to ``sales_processing.completed_sales_quantity`` and the
  approved eligible Top 3 category scope.
- Transparently discloses export cutoff dates, excluded partial months, and any
  unobserved calendar gap between historical exports and upcoming future dates.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
import math

import numpy as np
import pandas as pd

from analytics_calculations import exclude_incomplete_latest_month
from forecasting_calculations import (
    calculate_seasonal_indices,
    forecast_values,
)
from methodology_config import ES_ALPHA_CANDIDATES, GROSS_REVENUE_COLUMN
from sales_processing import completed_sales_quantity
from utils.release_presentation import item_code


AUTO_MODEL_LABEL = "Auto (Best Validated Model)"
MODEL_CHOICES: tuple[str, ...] = (
    AUTO_MODEL_LABEL,
    "Exponential Smoothing + Seasonal",
    "Moving Average + Seasonal",
    "Exponential Smoothing",
    "Moving Average",
    "Linear Regression",
)

HORIZON_CONFIG: dict[str, dict[str, object]] = {
    "3m": {"label": "Next 3 Months", "freq": "M", "steps": 3, "history_tail": 15},
    "6m": {"label": "Next 6 Months", "freq": "M", "steps": 6, "history_tail": 18},
    "12m": {"label": "Next 12 Months", "freq": "M", "steps": 12, "history_tail": 24},
    "14d": {"label": "Next 14 Days", "freq": "D", "steps": 14, "history_tail": 35},
    "30d": {"label": "Next 30 Days", "freq": "D", "steps": 30, "history_tail": 45},
}

Z_80 = 1.2815515655446004  # Two-sided 80% normal quantile


@dataclass(frozen=True)
class FutureProjectionBundle:
    """Structured output consumed by the Sales Forecast future outlook view."""

    status: str
    reason: str
    horizon_key: str
    horizon_label: str
    frequency: str
    anchor_mode: str
    selected_model_option: str
    chart_series: pd.DataFrame
    all_model_series: pd.DataFrame
    category_summary: pd.DataFrame
    model_validation: pd.DataFrame
    product_projections: pd.DataFrame
    metadata: dict[str, object]


def _empty_bundle(
    reason: str,
    *,
    horizon_key: str = "6m",
    anchor_mode: str = "upcoming",
    selected_model_option: str = AUTO_MODEL_LABEL,
) -> FutureProjectionBundle:
    cfg = HORIZON_CONFIG.get(horizon_key, HORIZON_CONFIG["6m"])
    return FutureProjectionBundle(
        status="unavailable",
        reason=reason,
        horizon_key=horizon_key,
        horizon_label=str(cfg["label"]),
        frequency=str(cfg["freq"]),
        anchor_mode=anchor_mode,
        selected_model_option=selected_model_option,
        chart_series=pd.DataFrame(
            columns=[
                "Time", "PeriodLabel", "Segment", "Category", "Model",
                "Demand", "Low", "High", "ProjectedSales",
            ]
        ),
        all_model_series=pd.DataFrame(
            columns=["Time", "PeriodLabel", "Segment", "Model", "Demand"]
        ),
        category_summary=pd.DataFrame(
            columns=[
                "Category", "SelectedModel", "FutureUnits", "LowUnits", "HighUnits",
                "PriorUnits", "ChangePct", "FutureSales", "UnitPrice",
                "SharePct", "MAE", "RMSE", "MAPE", "R2", "ReliabilityPct",
            ]
        ),
        model_validation=pd.DataFrame(
            columns=[
                "Category", "Model", "MAE", "RMSE", "MAPE", "R2",
                "ReliabilityPct", "Selected", "ParamSummary",
            ]
        ),
        product_projections=pd.DataFrame(
            columns=[
                "ProductKey", "SKU", "ItemCode", "Product", "Variation", "Category",
                "HistoricalAvgUnits", "ProjectedUnits", "LowUnits", "HighUnits",
                "UnitPrice", "ProjectedSales", "Trend", "TrendPct", "Model",
            ]
        ),
        metadata={},
    )


def _extract_qualifying_sales(
    transactions: pd.DataFrame | None,
    eligible_categories: Sequence[str],
) -> tuple[pd.DataFrame, date | None]:
    """Return qualifying sales rows restricted to approved eligible categories."""
    if not isinstance(transactions, pd.DataFrame) or transactions.empty:
        return pd.DataFrame(), None
    required = {"order_date", "final_category", "Quantity"}
    if not required.issubset(transactions.columns):
        return pd.DataFrame(), None

    allowed = [str(c).strip() for c in eligible_categories if str(c).strip()]
    if not allowed:
        return pd.DataFrame(), None

    cols = [
        c for c in (
            "order_date", "final_category", "Quantity", "Order Status",
            GROSS_REVENUE_COLUMN, "Deal Price", "product_key",
            "SKU Reference No.", "final_base_product_name", "Product Name",
            "standardized_variation_name", "Variation Name",
        )
        if c in transactions.columns
    ]
    frame = transactions.loc[:, cols].copy()
    dates = pd.to_datetime(frame["order_date"], errors="coerce")
    valid_dates = dates.dropna()
    if valid_dates.empty:
        return pd.DataFrame(), None
    export_end = valid_dates.max().date()

    frame["_date"] = dates.dt.normalize()
    frame["_cat"] = frame["final_category"].astype("string").str.strip()
    frame = frame.loc[frame["_date"].notna() & frame["_cat"].isin(allowed)].copy()
    if frame.empty:
        return pd.DataFrame(), export_end

    qty = pd.to_numeric(frame["Quantity"], errors="coerce")
    if "Order Status" in frame.columns:
        units = completed_sales_quantity(frame["Order Status"], qty, frame["_date"])
    else:
        units = qty.where(qty.gt(0) & np.isfinite(qty), 0.0).fillna(0.0).astype(float)

    if GROSS_REVENUE_COLUMN in frame.columns:
        rev = pd.to_numeric(frame[GROSS_REVENUE_COLUMN], errors="coerce").fillna(0.0)
    elif "Deal Price" in frame.columns:
        rev = (pd.to_numeric(frame["Deal Price"], errors="coerce").fillna(0.0) * units)
    else:
        rev = pd.Series(0.0, index=frame.index, dtype=float)
    rev = rev.where(units.gt(0) & rev.ge(0) & np.isfinite(rev), 0.0).astype(float)

    frame["_units"] = units
    frame["_revenue"] = rev
    qualifying = frame.loc[frame["_units"].gt(0)].copy()
    return qualifying, export_end


def _month_seasonal_factors(times: pd.DatetimeIndex, values: np.ndarray) -> dict[int, float]:
    """Compute 12-month multiplicative seasonal factors via TA-approved helper."""
    df = pd.DataFrame({"Time": times, "Demand": values, "Category": "C"})
    indices = calculate_seasonal_indices(df, frequency="M", season_length=12)
    # Map ordinal % 12 -> calendar month (1..12) using the observed times
    pos_to_factor = dict(zip(indices["Season Position"], indices["Seasonal Index"]))
    month_factors: dict[int, float] = {}
    for ts in times:
        pos = int(ts.to_period("M").ordinal % 12)
        month_factors[int(ts.month)] = float(pos_to_factor.get(pos, 1.0))
    for m in range(1, 13):
        month_factors.setdefault(m, 1.0)
    return month_factors


def _dow_seasonal_factors(times: pd.DatetimeIndex, values: np.ndarray) -> dict[int, float]:
    """Compute 7-day day-of-week multiplicative seasonal factors (Mon=0..Sun=6)."""
    overall = float(np.mean(values)) if len(values) else 0.0
    if overall <= 0.0 or len(values) < 14:
        return {d: 1.0 for d in range(7)}
    ser = pd.Series(values, index=times)
    by_dow = ser.groupby(times.dayofweek).mean()
    factors = {d: float(by_dow.get(d, overall) / overall) for d in range(7)}
    mean_f = float(np.mean(list(factors.values())))
    if mean_f > 0:
        factors = {d: v / mean_f for d, v in factors.items()}
    return factors


def _predict_series(
    times: pd.DatetimeIndex,
    values: np.ndarray,
    method: str,
    steps: int,
    *,
    frequency: str,
    window: int,
    alpha: float,
    future_times: pd.DatetimeIndex,
) -> np.ndarray:
    """Generate ``steps`` forward predictions for one TA-approved model."""
    values = np.asarray(values, dtype=float)
    if method == "Moving Average":
        w = min(window, max(1, len(values)))
        return np.maximum(forecast_values(values, "Moving Average", steps, window=w), 0.0)
    if method == "Exponential Smoothing":
        return np.maximum(forecast_values(values, "Exponential Smoothing", steps, alpha=alpha), 0.0)
    if method == "Linear Regression":
        if len(values) < 2:
            return np.repeat(max(float(values[-1]) if len(values) else 0.0, 0.0), steps)
        # Fit OLS on recent structural window (up to 24 months or 90 days) so long-ago
        # launch ramps do not distort current slope, while retaining full short histories.
        cap = 24 if frequency == "M" else 90
        fit_vals = values[-cap:] if len(values) > cap else values
        return np.maximum(forecast_values(fit_vals, "Linear Regression", steps), 0.0)
    if method in ("Moving Average + Seasonal", "Exponential Smoothing + Seasonal"):
        if frequency == "M":
            factors = _month_seasonal_factors(times, values)
            hist_f = np.array([factors[int(ts.month)] for ts in times], dtype=float)
            fut_f = np.array([factors[int(ts.month)] for ts in future_times], dtype=float)
        else:
            factors = _dow_seasonal_factors(times, values)
            hist_f = np.array([factors[int(ts.dayofweek)] for ts in times], dtype=float)
            fut_f = np.array([factors[int(ts.dayofweek)] for ts in future_times], dtype=float)
        # Deseasonalize before smoothing, then re-apply target period seasonal index
        # so multi-step projections reflect genuine calendar seasonality without double-counting.
        safe_hist_f = np.where(hist_f > 1e-6, hist_f, 1.0)
        deseason = values / safe_hist_f
        if method == "Moving Average + Seasonal":
            w = min(window, max(1, len(deseason)))
            base = forecast_values(deseason, "Moving Average", steps, window=w)
        else:
            base = forecast_values(deseason, "Exponential Smoothing", steps, alpha=alpha)
        return np.maximum(base * fut_f, 0.0)
    raise ValueError(f"Unsupported forecasting method: {method}")


def _tune_ma_and_es(
    values: np.ndarray,
    *,
    frequency: str,
) -> tuple[int, float]:
    """Select best MA window and ES alpha via rolling 1-step RMSE on history."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    candidate_windows = (3, 6, 12) if frequency == "M" else (7, 14, 30)
    valid_windows = [w for w in candidate_windows if w < n]
    if not valid_windows:
        best_window = max(1, min(3, n))
    else:
        val_count = min(6 if frequency == "M" else 14, n - max(valid_windows))
        val_count = max(1, val_count)
        start_idx = n - val_count
        best_window = valid_windows[0]
        best_rmse = math.inf
        for w in valid_windows:
            errs = []
            for idx in range(max(w, start_idx), n):
                pred = float(np.mean(values[idx - w : idx]))
                errs.append(values[idx] - pred)
            if errs:
                rmse = float(np.sqrt(np.mean(np.square(errs))))
                if rmse < best_rmse:
                    best_rmse = rmse
                    best_window = w

    best_alpha = 0.3
    if n >= 3:
        val_count = min(6 if frequency == "M" else 14, n - 1)
        start_idx = n - val_count
        best_rmse = math.inf
        for alpha in ES_ALPHA_CANDIDATES:
            level = float(values[0])
            errs = []
            for idx in range(1, n):
                if idx >= start_idx:
                    errs.append(values[idx] - level)
                level = alpha * float(values[idx]) + (1.0 - alpha) * level
            if errs:
                rmse = float(np.sqrt(np.mean(np.square(errs))))
                if rmse < best_rmse:
                    best_rmse = rmse
                    best_alpha = float(alpha)

    return int(best_window), float(best_alpha)


def _score_errors(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    """Compute MAE, RMSE, Adjusted MAPE (floor 1.0), R2, and Reliability (0-100)."""
    err = actual - predicted
    mae = float(np.mean(np.abs(err))) if len(actual) else float("nan")
    rmse = float(np.sqrt(np.mean(np.square(err)))) if len(actual) else float("nan")
    if len(actual):
        denom = np.maximum(np.abs(actual), 1.0)
        mape = float(np.mean(np.abs(err) / denom) * 100.0)
    else:
        mape = float("nan")
    r2 = float("nan")
    if len(actual) >= 2 and not np.allclose(actual, actual[0]):
        sst = float(np.sum(np.square(actual - np.mean(actual))))
        if sst > 0:
            r2 = 1.0 - float(np.sum(np.square(err))) / sst
    reliability = float(np.clip(100.0 - mape, 0.0, 100.0)) if np.isfinite(mape) else float("nan")
    return {
        "MAE": mae,
        "RMSE": rmse,
        "MAPE": mape,
        "R2": r2,
        "ReliabilityPct": reliability,
    }


def _evaluate_category_models(
    times: pd.DatetimeIndex,
    values: np.ndarray,
    *,
    frequency: str,
) -> tuple[list[dict[str, object]], str, int, float]:
    """Run rolling validation across TA-approved models and pick the winner."""
    n = len(values)
    window, alpha = _tune_ma_and_es(values, frequency=frequency)

    seasonal_ready = (n >= 24) if frequency == "M" else (n >= 28)
    methods = [
        "Moving Average",
        "Exponential Smoothing",
        "Linear Regression",
    ]
    if seasonal_ready:
        methods.extend(["Moving Average + Seasonal", "Exponential Smoothing + Seasonal"])

    min_train = (12 if seasonal_ready else min(3, max(1, n - 1))) if frequency == "M" else (
        21 if seasonal_ready else min(7, max(2, n - 1))
    )
    val_max = 6 if frequency == "M" else 14
    val_count = min(val_max, max(1, n - min_train))
    val_origins = list(range(n - val_count, n)) if n > min_train else []

    scored: list[dict[str, object]] = []
    for method in methods:
        if not val_origins:
            # Extremely short history (< 4 periods): fall back to in-sample residual scale
            preds_eval = np.repeat(float(np.mean(values)), len(values))
            metrics = _score_errors(values, preds_eval)
        else:
            actuals_list: list[float] = []
            preds_list: list[float] = []
            for idx in val_origins:
                train_t = times[:idx]
                train_v = values[:idx]
                target_t = times[idx : idx + 1]
                # Seasonal requires 24 months / 14 days inside training fold too
                eff_method = method
                if method.endswith("+ Seasonal"):
                    if (frequency == "M" and len(train_v) < 24) or (frequency == "D" and len(train_v) < 14):
                        eff_method = method.replace(" + Seasonal", "")
                p = _predict_series(
                    train_t, train_v, eff_method, 1,
                    frequency=frequency, window=window, alpha=alpha,
                    future_times=target_t,
                )
                actuals_list.append(float(values[idx]))
                preds_list.append(float(p[0]))
            metrics = _score_errors(np.asarray(actuals_list), np.asarray(preds_list))

        param_desc = (
            f"Window = {window} {'mo' if frequency == 'M' else 'd'}"
            if method.startswith("Moving Average")
            else f"α = {alpha:.1f}"
            if method.startswith("Exponential Smoothing")
            else "OLS trend"
        )
        if method.endswith("+ Seasonal"):
            param_desc += " × 12-mo seasonal" if frequency == "M" else " × 7-day seasonal"

        scored.append(
            {
                "Model": method,
                "MAE": metrics["MAE"],
                "RMSE": metrics["RMSE"],
                "MAPE": metrics["MAPE"],
                "R2": metrics["R2"],
                "ReliabilityPct": metrics["ReliabilityPct"],
                "ParamSummary": param_desc,
            }
        )

    # Select lowest MAPE, tie-break RMSE, then prefer seasonal-aware stability
    def sort_key(row: dict[str, object]) -> tuple:
        mape_v = float(row["MAPE"]) if np.isfinite(row["MAPE"]) else math.inf
        rmse_v = float(row["RMSE"]) if np.isfinite(row["RMSE"]) else math.inf
        return (mape_v, rmse_v, str(row["Model"]))

    winner = min(scored, key=sort_key)["Model"]
    for row in scored:
        row["Selected"] = row["Model"] == winner
    return scored, str(winner), window, alpha


def _period_label(ts: pd.Timestamp, frequency: str) -> str:
    if frequency == "M":
        return ts.strftime("%b %Y")
    return f"{ts:%b} {ts.day}, {ts:%Y}"


def build_future_forecast_projection(
    transactions: pd.DataFrame | None,
    eligible_categories: Sequence[str],
    *,
    horizon_key: str = "6m",
    selected_model: str = AUTO_MODEL_LABEL,
    anchor_mode: str = "upcoming",
    category_filter: str = "All Eligible Categories",
    search_query: str = "",
    today: date | None = None,
) -> FutureProjectionBundle:
    """Compute validated multi-step future demand & sales projections."""
    if horizon_key not in HORIZON_CONFIG:
        horizon_key = "6m"
    cfg = HORIZON_CONFIG[horizon_key]
    frequency = str(cfg["freq"])
    horizon_steps = int(cfg["steps"])
    history_tail = int(cfg["history_tail"])
    horizon_label = str(cfg["label"])
    today_date = today or date.today()
    today_ts = pd.Timestamp(today_date).normalize()

    qualifying, export_end = _extract_qualifying_sales(transactions, eligible_categories)
    if qualifying.empty:
        return _empty_bundle(
            "Future demand projections require recorded qualifying sales history in the eligible categories.",
            horizon_key=horizon_key,
            anchor_mode=anchor_mode,
            selected_model_option=selected_model,
        )

    # For monthly horizons, exclude incomplete latest month so partial-month drops
    # never pull the forecast downward artificially.
    excluded_partial_month: str | None = None
    if frequency == "M":
        full_month_tx = exclude_incomplete_latest_month(
            qualifying, date_column="_date", coverage_end=export_end
        )
        export_ts = pd.Timestamp(export_end).normalize()
        export_month_end = (export_ts + pd.offsets.MonthEnd(0)).normalize()
        is_export_partial = export_ts < export_month_end
        source_tx = full_month_tx if not full_month_tx.empty else qualifying
        if is_export_partial and (
            len(full_month_tx) < len(qualifying)
            or export_ts.to_period("M") > source_tx["_date"].max().to_period("M")
        ):
            excluded_partial_month = export_ts.strftime("%B %Y")
    else:
        source_tx = qualifying

    all_cats = sorted(source_tx["_cat"].dropna().astype(str).unique().tolist())
    active_cats = (
        [category_filter]
        if category_filter and category_filter != "All Eligible Categories" and category_filter in all_cats
        else all_cats
    )
    if not active_cats:
        return _empty_bundle(
            "No eligible categories match the active selection.",
            horizon_key=horizon_key,
            anchor_mode=anchor_mode,
            selected_model_option=selected_model,
        )

    source_tx = source_tx.loc[source_tx["_cat"].isin(active_cats)].copy()
    source_tx["_period"] = source_tx["_date"].dt.to_period(frequency)

    # Build continuous calendar per category up to the last active observed period
    min_period = source_tx["_period"].min()
    max_active_period = source_tx["_period"].max()
    if pd.isna(min_period) or pd.isna(max_active_period):
        return _empty_bundle(
            "Valid sales dates are required to project future demand.",
            horizon_key=horizon_key,
            anchor_mode=anchor_mode,
            selected_model_option=selected_model,
        )

    full_periods = pd.period_range(min_period, max_active_period, freq=frequency)
    full_times = full_periods.to_timestamp()

    # Determine future projection window & optional gap bridge
    if frequency == "M":
        current_period = today_ts.to_period("M")
        if anchor_mode == "upcoming" and current_period > max_active_period:
            future_start_period = current_period
            gap_steps = max(0, int(future_start_period.ordinal - max_active_period.ordinal) - 1)
        else:
            future_start_period = max_active_period + 1
            gap_steps = 0
        total_forward_steps = gap_steps + horizon_steps
        forward_periods = pd.period_range(
            max_active_period + 1, periods=total_forward_steps, freq="M"
        )
        forward_times = forward_periods.to_timestamp()
        future_only_times = forward_times[gap_steps:]
        has_gap_bridge = gap_steps > 0
        daily_calendar_shifted = False
    else:
        # Daily horizon (14d / 30d)
        next_day_period = (today_ts + pd.Timedelta(days=1)).to_period("D")
        raw_gap = int(next_day_period.ordinal - max_active_period.ordinal) - 1
        if anchor_mode == "upcoming" and raw_gap > 0:
            if raw_gap <= 30:
                gap_steps = raw_gap
                total_forward_steps = gap_steps + horizon_steps
                forward_periods = pd.period_range(
                    max_active_period + 1, periods=total_forward_steps, freq="D"
                )
                forward_times = forward_periods.to_timestamp()
                future_only_times = forward_times[gap_steps:]
                has_gap_bridge = True
                daily_calendar_shifted = False
            else:
                # Large daily gap (>30 days): project directly onto upcoming calendar
                # days using active-tail level + day-of-week seasonality so the chart
                # stays readable instead of compressing 200+ empty bridge days.
                gap_steps = 0
                total_forward_steps = horizon_steps
                forward_periods = pd.period_range(
                    next_day_period, periods=horizon_steps, freq="D"
                )
                forward_times = forward_periods.to_timestamp()
                future_only_times = forward_times
                has_gap_bridge = False
                daily_calendar_shifted = True
        else:
            gap_steps = 0
            total_forward_steps = horizon_steps
            forward_periods = pd.period_range(
                max_active_period + 1, periods=horizon_steps, freq="D"
            )
            forward_times = forward_periods.to_timestamp()
            future_only_times = forward_times
            has_gap_bridge = False
            daily_calendar_shifted = False

    # Verified unit prices per category (qualifying revenue / qualifying units)
    cat_totals = source_tx.groupby("_cat", as_index=True).agg(
        units=("_units", "sum"),
        revenue=("_revenue", "sum"),
    )
    cat_unit_prices = {
        cat: float(row["revenue"] / row["units"]) if row["units"] > 0 else 0.0
        for cat, row in cat_totals.iterrows()
    }

    per_cat_history: dict[str, np.ndarray] = {}
    per_cat_forward: dict[str, np.ndarray] = {}
    per_cat_half_widths: dict[str, np.ndarray] = {}
    per_cat_all_models: dict[str, dict[str, np.ndarray]] = {}
    validation_rows: list[dict[str, object]] = []
    category_summary_rows: list[dict[str, object]] = []

    for cat in active_cats:
        cat_tx = source_tx.loc[source_tx["_cat"] == cat]
        grouped = cat_tx.groupby("_period")["_units"].sum()
        series_vals = grouped.reindex(full_periods, fill_value=0.0).to_numpy(dtype=float)
        # Trim leading zeros before the category's first sale so early empty years
        # do not distort its average or linear regression slope.
        nonzero_idx = np.flatnonzero(series_vals > 0)
        if len(nonzero_idx) == 0:
            continue
        first_pos = int(nonzero_idx[0])
        cat_times = full_times[first_pos:]
        cat_vals = series_vals[first_pos:]

        scored_models, best_model, window, alpha = _evaluate_category_models(
            cat_times, cat_vals, frequency=frequency
        )
        available_names = {str(r["Model"]) for r in scored_models}
        chosen_model = (
            best_model
            if selected_model == AUTO_MODEL_LABEL or selected_model not in available_names
            else selected_model
        )

        # Compute forward predictions for EVERY candidate model so comparison overlay works
        model_preds: dict[str, np.ndarray] = {}
        for row in scored_models:
            m_name = str(row["Model"])
            model_preds[m_name] = _predict_series(
                cat_times, cat_vals, m_name, total_forward_steps,
                frequency=frequency, window=window, alpha=alpha,
                future_times=forward_times,
            )
            validation_rows.append({"Category": cat, **row})

        chosen_preds = model_preds[chosen_model]
        chosen_metrics = next(r for r in scored_models if r["Model"] == chosen_model)

        # Empirical residual scale sigma from rolling out-of-sample RMSE
        rmse_val = float(chosen_metrics["RMSE"]) if np.isfinite(chosen_metrics["RMSE"]) else 0.0
        if rmse_val <= 0.0:
            rmse_val = float(np.std(cat_vals)) if len(cat_vals) > 1 else 0.15 * float(np.mean(cat_vals))
        step_numbers = np.arange(1, total_forward_steps + 1, dtype=float)
        # Scale uncertainty smoothly with forecast step horizon (capped at 12 steps)
        horizon_scale = np.sqrt(1.0 + 0.15 * (np.minimum(step_numbers, 12.0) - 1.0))
        half_widths = Z_80 * rmse_val * horizon_scale

        per_cat_history[cat] = series_vals
        per_cat_forward[cat] = chosen_preds
        per_cat_half_widths[cat] = half_widths
        per_cat_all_models[cat] = model_preds

        future_slice = chosen_preds[gap_steps:]
        future_hw = half_widths[gap_steps:]
        future_units = float(np.sum(future_slice))
        low_units = float(np.sum(np.maximum(future_slice - future_hw, 0.0)))
        high_units = float(np.sum(future_slice + future_hw))

        prior_window = min(horizon_steps, len(cat_vals))
        prior_units = float(np.sum(cat_vals[-prior_window:])) if prior_window > 0 else 0.0
        if prior_window > 0 and prior_window < horizon_steps:
            prior_units = prior_units * (horizon_steps / prior_window)
        change_pct = (
            ((future_units - prior_units) / prior_units) * 100.0
            if prior_units > 0
            else float("nan")
        )
        unit_price = cat_unit_prices.get(cat, 0.0)

        category_summary_rows.append(
            {
                "Category": cat,
                "SelectedModel": chosen_model,
                "FutureUnits": future_units,
                "LowUnits": low_units,
                "HighUnits": high_units,
                "PriorUnits": prior_units,
                "ChangePct": change_pct,
                "FutureSales": future_units * unit_price,
                "UnitPrice": unit_price,
                "MAE": float(chosen_metrics["MAE"]),
                "RMSE": float(chosen_metrics["RMSE"]),
                "MAPE": float(chosen_metrics["MAPE"]),
                "R2": float(chosen_metrics["R2"]),
                "ReliabilityPct": float(chosen_metrics["ReliabilityPct"]),
            }
        )

    if not category_summary_rows:
        return _empty_bundle(
            "Insufficient active sales history to generate future demand predictions.",
            horizon_key=horizon_key,
            anchor_mode=anchor_mode,
            selected_model_option=selected_model,
        )

    cat_summary_df = (
        pd.DataFrame(category_summary_rows)
        .sort_values("FutureUnits", ascending=False, kind="stable")
        .reset_index(drop=True)
    )
    total_future_units = float(cat_summary_df["FutureUnits"].sum())
    cat_summary_df["SharePct"] = (
        (cat_summary_df["FutureUnits"] / total_future_units) * 100.0
        if total_future_units > 0
        else 0.0
    )

    # Aggregate chart timeline: trailing historical tail + optional gap bridge + future forecast
    hist_start_idx = max(0, len(full_times) - history_tail)
    hist_times_tail = full_times[hist_start_idx:]
    agg_hist = np.zeros(len(hist_times_tail), dtype=float)
    agg_hist_sales = np.zeros(len(hist_times_tail), dtype=float)
    agg_fwd = np.zeros(total_forward_steps, dtype=float)
    agg_fwd_sales = np.zeros(total_forward_steps, dtype=float)
    agg_hw_sq = np.zeros(total_forward_steps, dtype=float)

    for cat in per_cat_history:
        price = cat_unit_prices.get(cat, 0.0)
        h_slice = per_cat_history[cat][hist_start_idx:]
        f_slice = per_cat_forward[cat]
        agg_hist += h_slice
        agg_hist_sales += h_slice * price
        agg_fwd += f_slice
        agg_fwd_sales += f_slice * price
        agg_hw_sq += np.square(per_cat_half_widths[cat])

    agg_hw = np.sqrt(agg_hw_sq)
    display_model_label = (
        cat_summary_df["SelectedModel"].iloc[0]
        if len(cat_summary_df) == 1
        else (selected_model if selected_model != AUTO_MODEL_LABEL else "Auto-Selected Best")
    )
    scope_cat_label = active_cats[0] if len(active_cats) == 1 else "All Eligible Categories"

    chart_rows: list[dict[str, object]] = []
    for ts, dem, sls in zip(hist_times_tail, agg_hist, agg_hist_sales):
        chart_rows.append(
            {
                "Time": ts,
                "PeriodLabel": _period_label(ts, frequency),
                "Segment": "Historical Actual",
                "Category": scope_cat_label,
                "Model": "Observed Sales",
                "Demand": float(dem),
                "Low": float(dem),
                "High": float(dem),
                "ProjectedSales": float(sls),
            }
        )
    for step_idx, (ts, dem, hw, sls) in enumerate(
        zip(forward_times, agg_fwd, agg_hw, agg_fwd_sales)
    ):
        seg = "Unobserved Gap Bridge" if step_idx < gap_steps else "Future Forecast"
        chart_rows.append(
            {
                "Time": ts,
                "PeriodLabel": _period_label(ts, frequency),
                "Segment": seg,
                "Category": scope_cat_label,
                "Model": display_model_label,
                "Demand": float(dem),
                "Low": float(max(0.0, dem - hw)),
                "High": float(dem + hw),
                "ProjectedSales": float(sls),
            }
        )
    chart_df = pd.DataFrame(chart_rows)

    # All-model comparison series for optional overlay chart
    common_models = sorted(
        set.intersection(*(set(m.keys()) for m in per_cat_all_models.values()))
    )
    all_model_rows: list[dict[str, object]] = []
    for m_name in common_models:
        m_agg = np.sum([per_cat_all_models[cat][m_name] for cat in per_cat_all_models], axis=0)
        for step_idx, (ts, dem) in enumerate(zip(forward_times, m_agg)):
            seg = "Unobserved Gap Bridge" if step_idx < gap_steps else "Future Forecast"
            all_model_rows.append(
                {
                    "Time": ts,
                    "PeriodLabel": _period_label(ts, frequency),
                    "Segment": seg,
                    "Model": m_name,
                    "Demand": float(dem),
                }
            )
    all_model_df = pd.DataFrame(all_model_rows)

    # Product-level future projections reconciled to category future totals
    product_df = _project_products(
        source_tx,
        cat_summary_df,
        frequency=frequency,
        horizon_steps=horizon_steps,
        max_active_period=max_active_period,
        search_query=search_query,
    )

    val_df = pd.DataFrame(validation_rows)
    if not val_df.empty:
        val_df = val_df.sort_values(
            ["Category", "Selected", "MAPE", "RMSE"],
            ascending=[True, False, True, True],
            kind="stable",
        ).reset_index(drop=True)

    metadata = {
        "export_end_date": export_end,
        "excluded_partial_month": excluded_partial_month,
        "history_start": full_times[0].date(),
        "history_end": full_times[-1].date(),
        "history_periods": len(full_times),
        "future_start": future_only_times[0].date(),
        "future_end": future_only_times[-1].date(),
        "gap_steps": int(gap_steps),
        "has_gap_bridge": bool(has_gap_bridge),
        "daily_calendar_shifted": bool(daily_calendar_shifted),
        "active_categories": active_cats,
        "winning_models": dict(zip(cat_summary_df["Category"], cat_summary_df["SelectedModel"])),
    }

    return FutureProjectionBundle(
        status="ready",
        reason="",
        horizon_key=horizon_key,
        horizon_label=horizon_label,
        frequency=frequency,
        anchor_mode=anchor_mode,
        selected_model_option=selected_model,
        chart_series=chart_df,
        all_model_series=all_model_df,
        category_summary=cat_summary_df,
        model_validation=val_df,
        product_projections=product_df,
        metadata=metadata,
    )


def _project_products(
    source_tx: pd.DataFrame,
    cat_summary_df: pd.DataFrame,
    *,
    frequency: str,
    horizon_steps: int,
    max_active_period: pd.Period,
    search_query: str = "",
) -> pd.DataFrame:
    """Allocate validated category future projections cleanly to active products."""
    cols = [
        "ProductKey", "SKU", "ItemCode", "Product", "Variation", "Category",
        "HistoricalAvgUnits", "ProjectedUnits", "LowUnits", "HighUnits",
        "UnitPrice", "ProjectedSales", "Trend", "TrendPct", "Model",
    ]
    if source_tx.empty or cat_summary_df.empty:
        return pd.DataFrame(columns=cols)

    work = source_tx.copy()
    if "product_key" not in work.columns:
        prod_fallback = (
            work["final_base_product_name"]
            if "final_base_product_name" in work.columns
            else work.get("Product Name", pd.Series("Unnamed product", index=work.index))
        )
        work["product_key"] = prod_fallback.astype(str)
    prod_col = "final_base_product_name" if "final_base_product_name" in work.columns else (
        "Product Name" if "Product Name" in work.columns else "product_key"
    )
    var_col = "standardized_variation_name" if "standardized_variation_name" in work.columns else (
        "Variation Name" if "Variation Name" in work.columns else None
    )
    sku_col = "SKU Reference No." if "SKU Reference No." in work.columns else None

    # Weight recent active activity higher (65% recent window, 35% prior window)
    recent_span = 6 if frequency == "M" else 45
    prior_span = 6 if frequency == "M" else 45
    recent_start = max_active_period - (recent_span - 1)
    prior_start = recent_start - prior_span
    prior_end = recent_start - 1

    work["_is_recent"] = work["_period"] >= recent_start
    work["_is_prior"] = (work["_period"] >= prior_start) & (work["_period"] <= prior_end)
    work["_recent_units"] = work["_units"].where(work["_is_recent"], 0.0)
    work["_prior_units"] = work["_units"].where(work["_is_prior"], 0.0)

    meta_agg: dict[str, tuple[str, object]] = {
        "Product": (prod_col, "first"),
        "Category": ("_cat", "first"),
        "TotalUnits": ("_units", "sum"),
        "TotalRevenue": ("_revenue", "sum"),
        "RecentUnits": ("_recent_units", "sum"),
        "PriorUnits": ("_prior_units", "sum"),
        "ActivePeriods": ("_period", "nunique"),
    }
    if var_col:
        meta_agg["Variation"] = (var_col, lambda s: next((str(v).strip() for v in s.dropna() if str(v).strip()), ""))
    if sku_col:
        meta_agg["SKU"] = (sku_col, lambda s: next((str(v).strip() for v in s.dropna() if str(v).strip()), ""))

    grouped = work.groupby("product_key", as_index=False).agg(**meta_agg)
    if "Variation" not in grouped.columns:
        grouped["Variation"] = ""
    if "SKU" not in grouped.columns:
        grouped["SKU"] = ""

    # Blend recent + prior momentum; fall back to total historical units if both recent/prior are 0
    blended_weight = 0.65 * grouped["RecentUnits"] + 0.35 * grouped["PriorUnits"]
    grouped["_weight"] = np.where(blended_weight > 0, blended_weight, 0.10 * grouped["TotalUnits"])

    cat_lookup = cat_summary_df.set_index("Category").to_dict("index")
    out_rows: list[dict[str, object]] = []

    for cat, grp in grouped.groupby("Category", sort=True):
        cinfo = cat_lookup.get(cat)
        if not cinfo:
            continue
        w_sum = float(grp["_weight"].sum())
        if w_sum <= 0:
            continue
        cat_future = float(cinfo["FutureUnits"])
        cat_low = float(cinfo["LowUnits"])
        cat_high = float(cinfo["HighUnits"])
        cat_price = float(cinfo["UnitPrice"])
        cat_model = str(cinfo["SelectedModel"])

        for _, row in grp.iterrows():
            share = float(row["_weight"]) / w_sum
            proj_u = cat_future * share
            if proj_u < 0.005:
                continue
            low_u = cat_low * share
            high_u = cat_high * share
            tot_u = float(row["TotalUnits"])
            tot_r = float(row["TotalRevenue"])
            unit_p = (tot_r / tot_u) if (tot_u > 0 and tot_r > 0) else cat_price
            rec_u = float(row["RecentUnits"])
            pri_u = float(row["PriorUnits"])
            if pri_u > 0 and rec_u > 0:
                trend_pct = ((rec_u - pri_u) / pri_u) * 100.0
                trend_lbl = "Growing" if trend_pct >= 10.0 else "Declining" if trend_pct <= -10.0 else "Stable"
            elif rec_u > 0 and pri_u == 0:
                trend_pct = float("nan")
                trend_lbl = "Growing"
            elif rec_u == 0 and pri_u > 0:
                trend_pct = -100.0
                trend_lbl = "Slowing"
            else:
                trend_pct = float("nan")
                trend_lbl = "Steady"

            # Comparable historical baseline over the same horizon length
            active_p = max(1, int(row["ActivePeriods"]))
            hist_per_period = (rec_u / recent_span) if rec_u > 0 else (tot_u / active_p)
            hist_avg_horizon = hist_per_period * horizon_steps

            raw_sku = "" if pd.isna(row["SKU"]) else str(row["SKU"]).strip()
            out_rows.append(
                {
                    "ProductKey": str(row["product_key"]),
                    "SKU": raw_sku,
                    "ItemCode": item_code(raw_sku),
                    "Product": str(row["Product"] or "Unnamed product").strip(),
                    "Variation": str(row["Variation"] or "").strip(),
                    "Category": str(cat),
                    "HistoricalAvgUnits": float(hist_avg_horizon),
                    "ProjectedUnits": float(proj_u),
                    "LowUnits": float(low_u),
                    "HighUnits": float(high_u),
                    "UnitPrice": float(unit_p),
                    "ProjectedSales": float(proj_u * unit_p),
                    "Trend": trend_lbl,
                    "TrendPct": trend_pct,
                    "Model": cat_model,
                }
            )

    if not out_rows:
        return pd.DataFrame(columns=cols)

    result = pd.DataFrame(out_rows).sort_values(
        "ProjectedUnits", ascending=False, kind="stable"
    ).reset_index(drop=True)

    q = (search_query or "").strip()
    if q:
        mask = (
            result["Product"].astype("string").str.contains(q, case=False, regex=False, na=False)
            | result["Variation"].astype("string").str.contains(q, case=False, regex=False, na=False)
            | result["SKU"].astype("string").str.contains(q, case=False, regex=False, na=False)
            | result["ItemCode"].astype("string").str.contains(q, case=False, regex=False, na=False)
            | result["Category"].astype("string").str.contains(q, case=False, regex=False, na=False)
        )
        result = result.loc[mask].reset_index(drop=True)

    return result[cols]
