"""Week 2 SKU forecasts, nested temporal validation, and bottom-up totals.

Historical product keys are join identifiers, never fabricated SKUs. Forecasts
require explicit client approval or fresh, unambiguous current-catalog evidence.
"""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from analytics_calculations import (
    _clean_text,
    _require_columns,
    prepare_transactions,
    REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN,
)
from analytics_data import load_transactions
from category_scope import build_category_eligibility, selected_categories
from forecasting_calculations import (
    calculate_forecast_metrics,
    calculate_mape,
    exponential_smoothing,
    forecast_values,
    linear_regression,
    moving_average,
    prepare_forecasting_dataset,
    select_best_forecast_method,
)
from methodology_config import ForecastConfig


MAPPING_COLUMNS = ["product_key", "SKU", "Product", "Category", "active", "category_active", "client_approved"]
HISTORY_COLUMNS = ["Time", "Product Key", "SKU", "Product", "Category", "Demand", "Revenue", "Observed"]
DETAIL_COLUMNS = ["SKU", "Product", "Category", "Origin", "Time", "Step", "Method", "Actual", "Forecast", "MA Window", "ES Alpha"]
CATEGORY_VALIDATION_COLUMNS = ["Category", "Time", "Method", "Actual", "Forecast"]
METRIC_COLUMNS = ["SKU", "Product", "Category", "Method", "MAE", "RMSE", "MAPE", "Raw MAPE", "R2", "Validation Observations", "Zero Actual Count", "MAPE Status"]
FORECAST_COLUMNS = ["SKU", "Product", "Category", "Time", "Forecast", "Method", "MA Window", "ES Alpha", "MAE", "RMSE", "MAPE", "Raw MAPE", "MAPE Status", "Selection Basis", "R2"]
METHODS = ("Moving Average", "Exponential Smoothing", "Linear Regression")


def mapping_template(transactions: pd.DataFrame) -> pd.DataFrame:
    frame = prepare_transactions(transactions)
    result = frame[["Product Key", "SKU", "Product", "Category"]].drop_duplicates()
    # Multiple source SKU values for one key require an explicit reconciliation.
    result = result.groupby(["Product Key", "Product", "Category"], dropna=False)["SKU"].agg(
        lambda s: s.dropna().iloc[0] if s.dropna().nunique() == 1 else pd.NA
    ).reset_index().rename(columns={"Product Key": "product_key"})
    for column in ("active", "category_active", "client_approved"):
        result[column] = False
    return result[MAPPING_COLUMNS]


def validate_mapping(mapping: pd.DataFrame) -> pd.DataFrame:
    _require_columns(mapping, MAPPING_COLUMNS)
    optional = [c for c in ("catalog_active", "Eligibility Basis", "Stock As-Of Date", "Seller SKU", "Identity Basis") if c in mapping]
    result = mapping[MAPPING_COLUMNS + optional].copy()
    if "catalog_active" not in result:
        result["catalog_active"] = False
    for column in ("product_key", "SKU", "Product", "Category"):
        result[column] = _clean_text(result[column])
    if result["product_key"].isna().any() or result["product_key"].duplicated().any():
        raise ValueError("Mapping requires exactly one row per nonempty product_key")
    for column in ("active", "category_active", "client_approved", "catalog_active"):
        values = result[column].astype("string").str.strip().str.lower()
        if not values.isin(["true", "false", "1", "0"]).all():
            raise ValueError(f"{column} must explicitly contain true/false or 1/0")
        result[column] = values.isin(["true", "1"])
    approved = result["client_approved"] | result["catalog_active"]
    if result.loc[approved, ["SKU", "Product", "Category"]].isna().any().any():
        raise ValueError("Client-approved mappings require SKU, Product, and Category")
    for _, group in result.loc[result["SKU"].notna()].groupby("SKU"):
        if any(group[c].nunique(dropna=False) > 1 for c in ("Product", "Category", "active", "category_active", "client_approved", "catalog_active")):
            raise ValueError("Each SKU must have one consistent product, category, and eligibility state")
    if (result.groupby("Category")["category_active"].nunique() > 1).any():
        raise ValueError("Category activity must be consistent across its mapping rows")
    return result


def prepare_sku_history(
    transactions: pd.DataFrame, config: ForecastConfig,
    *, coverage_end: str | pd.Timestamp | None = None,
    confirmed_periods: pd.PeriodIndex | None = None,
) -> pd.DataFrame:
    """Aggregate per variation using the supplied export's calendar.

    With confirmed periods, reject missing coverage instead of zero-filling it.
    Without that evidence, continuity inside the export bounds is assumed.
    The last transaction date bounds the default; monthly mode drops a partial month.
    """
    frame = prepare_transactions(transactions)
    if frame.empty:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    if frame[["Time", "Product Key", "Product", "Category"]].isna().any().any():
        raise ValueError("Forecast history requires valid dates, product keys, products, and categories")
    if not np.isfinite(frame[["Gross Demand", "Gross Revenue"]].to_numpy(dtype=float)).all():
        raise ValueError("Forecast demand and revenue must be finite")
    cutoff = pd.Timestamp(coverage_end).normalize() if coverage_end is not None else frame["Time"].max().normalize()
    if pd.isna(cutoff):
        raise ValueError("coverage_end must be a valid date")
    period = cutoff.to_period(config.frequency)
    if cutoff < period.end_time.normalize():
        period -= 1
    frame = frame.loc[frame["Time"].dt.to_period(config.frequency).le(period),
                      ["Time", "Product Key", "SKU", "Product", "Category", "Gross Demand", "Gross Revenue"]].copy()
    if frame.empty:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    if confirmed_periods is not None:
        if confirmed_periods.freqstr != period.freqstr or confirmed_periods.hasnans:
            raise ValueError("Confirmed coverage periods must match the forecast frequency")
        required = pd.period_range(frame["Time"].min().to_period(config.frequency), period)
        uncovered = required.difference(confirmed_periods)
        if not uncovered.empty:
            raise ValueError(f"Unconfirmed source coverage beginning {uncovered[0]}; cannot fill missing periods with zero")
    frame["Time"] = frame["Time"].dt.to_period(config.frequency).dt.to_timestamp()
    parts = []
    for key, group in frame.groupby("Product Key", sort=True):
        if group["Product"].nunique() != 1 or group["Category"].nunique() != 1:
            raise ValueError(f"Conflicting product/category metadata for {key}")
        observed = group.groupby("Time").agg(Demand=("Gross Demand", "sum"), Revenue=("Gross Revenue", "sum"))
        periods = pd.period_range(group["Time"].min().to_period(config.frequency), period, freq=config.frequency).to_timestamp()
        data = observed.reindex(periods)
        data["Observed"] = data["Demand"].notna()
        data[["Demand", "Revenue"]] = data[["Demand", "Revenue"]].fillna(0.0)
        data["Product Key"] = key
        skus = group["SKU"].dropna().unique()
        data["SKU"] = skus[0] if len(skus) == 1 else pd.NA
        data["Product"] = group["Product"].iloc[0]
        data["Category"] = group["Category"].iloc[0]
        parts.append(data.rename_axis("Time").reset_index())
    return pd.concat(parts, ignore_index=True)[HISTORY_COLUMNS]


def _predict(data: pd.DataFrame, method: str, config: ForecastConfig, window: int, alpha: float, horizon: int) -> pd.DataFrame:
    arguments = dict(frequency=config.frequency, horizon=horizon)
    if method == "Moving Average":
        return moving_average(data, window=window, **arguments)
    if method == "Exponential Smoothing":
        return exponential_smoothing(data, alpha=alpha, **arguments)
    return linear_regression(data, **arguments)


def tune_parameters(train: pd.DataFrame, config: ForecastConfig) -> tuple[int, float, pd.DataFrame]:
    """Compare parameters on common inner holdout dates, using training only."""
    # Reserve at least one inner target, even for short histories.
    inner_horizon = min(config.horizon, max(1, len(train) - min(config.windows)))
    windows = sorted({w for w in config.windows if w <= len(train) - inner_horizon})
    if not windows:
        raise ValueError("Insufficient training history to validate an MA window")
    last = len(train) - inner_horizon
    first = max(max(windows), last - config.tuning_periods + 1)
    candidates = [("Moving Average", w, np.nan) for w in windows]
    candidates += [("Exponential Smoothing", 0, a) for a in sorted(set(config.es_alphas))]
    scores = []
    values = train["Demand"].to_numpy(dtype=float)
    for method, window, alpha in candidates:
        errors = []
        actuals = []
        if method == "Exponential Smoothing":
            levels = np.empty(len(values))
            levels[0] = values[0]
            for j in range(1, len(values)):
                levels[j] = alpha * values[j] + (1 - alpha) * levels[j - 1]
        for i in range(first, last + 1):
            prediction = (np.repeat(levels[i - 1], inner_horizon) if method == "Exponential Smoothing"
                          else forecast_values(values[:i], method, inner_horizon, window=window))
            target = values[i:i + inner_horizon]
            errors.extend(target - prediction)
            actuals.extend(target)
        actuals = np.asarray(actuals)
        errors = np.asarray(errors)
        mape = (float(np.mean(np.abs(errors) / np.maximum(actuals, config.mape_denominator_floor)) * 100)
                if config.mape_zero_policy == "denominator_floor" else
                np.nan if (actuals == 0).any() else float(np.mean(np.abs(errors) / actuals) * 100))
        scores.append({"Method": method, "MA Window": window if window else np.nan,
                       "ES Alpha": alpha, "RMSE": float(np.sqrt(np.mean(np.square(errors)))),
                       "MAE": float(np.mean(np.abs(errors))), "MAPE": mape,
                       "Tuning Observations": len(errors), "Tuning Horizon": inner_horizon,
                       "Tuning End": train["Time"].iloc[-1]})
    scores = pd.DataFrame(scores).sort_values(
        [config.primary_metric, config.secondary_metric, "MA Window", "ES Alpha"], kind="stable"
    )
    scores["Selection Basis"] = "Adjusted MAPE, RMSE" if config.mape_zero_policy == "denominator_floor" else (
        "RMSE fallback: MAPE undefined" if scores["MAPE"].isna().all() else "MAPE, RMSE")
    window = int(scores.loc[scores["Method"].eq("Moving Average"), "MA Window"].iloc[0])
    # Identical holdout counts make minimizing RMSE equivalent to minimizing SSE.
    es = scores.loc[scores["Method"].eq("Exponential Smoothing")].sort_values(
        ["RMSE", "MAE", "ES Alpha"], kind="stable")
    alpha = float(es["ES Alpha"].iloc[0])
    scores.loc[scores["Method"].eq("Exponential Smoothing"), "Selection Basis"] = "SSE (RMSE), MAE"
    return window, alpha, scores.reset_index(drop=True)


def _smoothing_levels(values: np.ndarray, alpha: float) -> np.ndarray:
    levels = np.empty(len(values))
    levels[0] = values[0]
    for index in range(1, len(values)):
        levels[index] = alpha * values[index] + (1 - alpha) * levels[index - 1]
    return levels


def _tune_parameter_values(
    values: np.ndarray, config: ForecastConfig, *, smoothing: dict[float, np.ndarray] | None = None,
) -> tuple[int, float]:
    """Numeric equivalent of nested tuning used only inside SKU backtests.

    `tune_parameters` also publishes the parameter-search audit and therefore
    intentionally constructs a DataFrame.  Reconstructing that audit at every
    rolling origin is unnecessary work; this helper preserves its selection
    rules while operating on the already validated numeric demand vector.
    """
    values = np.asarray(values, dtype=float)
    inner_horizon = min(config.horizon, max(1, len(values) - min(config.windows)))
    windows = sorted({window for window in config.windows if window <= len(values) - inner_horizon})
    if not windows:
        raise ValueError("Insufficient training history to validate an MA window")
    last = len(values) - inner_horizon
    first = max(max(windows), last - config.tuning_periods + 1)
    origins = np.arange(first, last + 1, dtype=int)
    actuals = np.concatenate([values[origin:origin + inner_horizon] for origin in origins])

    def score(errors: np.ndarray) -> tuple[float, float, float]:
        mae = float(np.mean(np.abs(errors)))
        rmse = float(np.sqrt(np.mean(np.square(errors))))
        if config.mape_zero_policy == "denominator_floor":
            mape = float(np.mean(np.abs(errors) / np.maximum(actuals, config.mape_denominator_floor)) * 100)
        else:
            mape = np.nan if (actuals == 0).any() else float(np.mean(np.abs(errors) / actuals) * 100)
        return mape, rmse, mae

    ma_candidates: list[tuple[float, float, int]] = []
    for window in windows:
        # Moving Average is recursive across a multi-step holdout: later
        # steps include earlier forecast values, exactly as forecast_values.
        history = np.empty((len(origins), window + inner_horizon), dtype=float)
        history[:, :window] = values[origins[:, None] - window + np.arange(window)]
        for step in range(inner_horizon):
            history[:, window + step] = np.mean(history[:, step:step + window], axis=1)
        predictions = history[:, -inner_horizon:].reshape(-1)
        mape, rmse, _ = score(actuals - predictions)
        # Pandas stable sort places undefined MAPE after finite scores.
        ma_candidates.append((mape, rmse, window))
    window = min(
        ma_candidates,
        key=lambda row: (not np.isfinite(row[0]), row[0] if np.isfinite(row[0]) else 0.0, row[1], row[2]),
    )[2]

    es_candidates: list[tuple[float, float, float]] = []
    for alpha in sorted(set(config.es_alphas)):
        levels = _smoothing_levels(values, alpha) if smoothing is None else smoothing[alpha]
        predictions = np.repeat(levels[origins - 1], inner_horizon)
        _, rmse, mae = score(actuals - predictions)
        # The approved implementation selects ES alpha by SSE/RMSE then MAE.
        es_candidates.append((rmse, mae, float(alpha)))
    alpha = min(es_candidates, key=lambda row: (row[0], row[1], row[2]))[2]
    return int(window), alpha


def backtest_sku(data: pd.DataFrame, config: ForecastConfig) -> pd.DataFrame:
    """All three methods share expanding origins and the same holdout horizon."""
    rows = []
    last_origin = len(data) - config.horizon
    first_origin = max(config.minimum_training_periods, last_origin - config.validation_periods + 1)
    if first_origin > last_origin:
        return pd.DataFrame(rows, columns=DETAIL_COLUMNS)

    sku_val = data["SKU"].iloc[0]
    prod_val = data["Product"].iloc[0]
    cat_val = data["Category"].iloc[0]
    demand_arr = pd.to_numeric(data["Demand"], errors="coerce").to_numpy(dtype=float)
    time_series = pd.to_datetime(data["Time"], errors="coerce").reset_index(drop=True)
    if time_series.isna().any():
        raise ValueError("Forecast history must contain valid dates")
    expected = pd.period_range(
        time_series.iloc[0].to_period(config.frequency), periods=len(time_series), freq=config.frequency
    ).to_timestamp()
    if not np.array_equal(expected.to_numpy(), time_series.to_numpy()):
        raise ValueError("Forecast dates must form a complete, ordered calendar before training and validation")
    if not np.isfinite(demand_arr).all() or (demand_arr < 0).any():
        # Fall back to _predict validation if malformed inputs are passed
        for origin in range(first_origin, last_origin + 1):
            train = data.iloc[:origin]
            window, alpha, _ = tune_parameters(train, config)
            actual = data.iloc[origin:origin + config.horizon]
            for method in METHODS:
                forecast = _predict(train, method, config, window, alpha, config.horizon)
                if not forecast["Time"].reset_index(drop=True).equals(actual["Time"].reset_index(drop=True)):
                    raise ValueError("Validation forecast dates must match the complete holdout calendar")
                for step, ((_, target), (_, prediction)) in enumerate(zip(actual.iterrows(), forecast.iterrows()), 1):
                    rows.append({"SKU": sku_val, "Product": prod_val,
                                 "Category": cat_val, "Origin": train["Time"].iloc[-1],
                                 "Time": target["Time"], "Step": step, "Method": method,
                                 "Actual": target["Demand"], "Forecast": prediction["Forecast"],
                                 "MA Window": window if method == "Moving Average" else np.nan,
                                 "ES Alpha": alpha if method == "Exponential Smoothing" else np.nan})
        return pd.DataFrame(rows, columns=DETAIL_COLUMNS)

    time_list = data["Time"].tolist()
    # An ES level at index t depends only on demand through t. Every origin
    # reads its training prefix from the same recurrence with identical arithmetic.
    smoothing = {
        alpha: _smoothing_levels(demand_arr[:last_origin], alpha)
        for alpha in sorted(set(config.es_alphas))
    }
    for origin in range(first_origin, last_origin + 1):
        window, alpha = _tune_parameter_values(demand_arr[:origin], config, smoothing=smoothing)
        origin_time = time_list[origin - 1]
        actual_demands = demand_arr[origin:origin + config.horizon]
        holdout_times = time_list[origin:origin + config.horizon]
        train_vals = demand_arr[:origin]
        for method in METHODS:
            if method == "Exponential Smoothing":
                preds = np.repeat(smoothing[alpha][origin - 1], config.horizon)
            else:
                preds = np.maximum(forecast_values(train_vals, method, config.horizon, window=window), 0.0)
            ma_w = window if method == "Moving Average" else np.nan
            es_a = alpha if method == "Exponential Smoothing" else np.nan
            for step in range(config.horizon):
                rows.append({
                    "SKU": sku_val, "Product": prod_val, "Category": cat_val,
                    "Origin": origin_time, "Time": holdout_times[step], "Step": step + 1,
                    "Method": method, "Actual": actual_demands[step], "Forecast": float(preds[step]),
                    "MA Window": ma_w, "ES Alpha": es_a,
                })
    return pd.DataFrame(rows, columns=DETAIL_COLUMNS)


def _reference_sku_metrics(detail: pd.DataFrame, config: ForecastConfig) -> pd.DataFrame:
    parts = []
    for sku, group in detail.groupby("SKU", sort=True):
        metrics = calculate_forecast_metrics(
            group, mape_zero_actual_policy=config.mape_zero_policy,
            mape_denominator_floor=config.mape_denominator_floor,
        )
        counts = group.groupby("Method").agg(
            **{"Validation Observations": ("Actual", "size"), "Zero Actual Count": ("Actual", lambda s: int(s.eq(0).sum()))}
        ).reset_index()
        metrics = metrics.merge(counts, on="Method", validate="one_to_one")
        raw = calculate_mape(group, zero_actual_policy="return_nan")
        metrics = metrics.merge(raw[["Method", "MAPE"]].rename(columns={"MAPE": "Raw MAPE"}),
                                on="Method", validate="one_to_one")
        metrics["SKU"] = sku
        metrics["Product"] = group["Product"].iloc[0]
        metrics["MAPE Status"] = np.where(metrics["Zero Actual Count"].gt(0), "Undefined: zero actual demand", "Defined")
        if config.mape_zero_policy == "denominator_floor":
            metrics["MAPE Status"] = f"Adjusted denominator floor: {config.mape_denominator_floor}"
        parts.append(metrics)
    return pd.concat(parts, ignore_index=True)[METRIC_COLUMNS] if parts else pd.DataFrame(columns=METRIC_COLUMNS)


def sku_metrics(detail: pd.DataFrame, config: ForecastConfig) -> pd.DataFrame:
    """Compute each SKU/method metric from one chronological validation vector.

    Same NumPy reduction order, finite/nonnegative checks and zero-demand
    policy as the public metric functions. Unusual inputs retain legacy checks.
    """
    if detail.empty:
        return pd.DataFrame(columns=METRIC_COLUMNS)
    if (config.mape_zero_policy not in {"return_nan", "denominator_floor"}
            or (config.mape_zero_policy == "denominator_floor" and
                (config.mape_denominator_floor is None or not np.isfinite(config.mape_denominator_floor)
                 or config.mape_denominator_floor <= 0))):
        return _reference_sku_metrics(detail, config)
    rows = []
    for sku, group in detail.groupby("SKU", sort=True):
        if group["Category"].nunique(dropna=False) != 1 or group["Category"].isna().any():
            return _reference_sku_metrics(detail, config)
        for method, part in group.groupby("Method", sort=True):
            actual = pd.to_numeric(part["Actual"], errors="coerce").to_numpy(dtype=float)
            predicted = pd.to_numeric(part["Forecast"], errors="coerce").to_numpy(dtype=float)
            if not (np.isfinite(actual) & np.isfinite(predicted)).all():
                raise ValueError("Validation actuals and forecasts must be finite; observations cannot be silently dropped")
            if (actual < 0).any() or (predicted < 0).any():
                raise ValueError("Validation demand and forecasts cannot be negative")
            error = actual - predicted
            nonzero = actual != 0.0
            raw = float(np.mean(np.abs(error / actual)) * 100) if nonzero.all() else np.nan
            mape = (float(np.mean(np.abs(error) / np.maximum(np.abs(actual), config.mape_denominator_floor)) * 100)
                    if config.mape_zero_policy == "denominator_floor" else raw)
            r2 = np.nan
            if len(actual) >= 2 and not np.all(actual == actual[0]):
                total = float(np.sum(np.square(actual - np.mean(actual))))
                if total != 0.0:
                    r2 = 1 - float(np.sum(np.square(error))) / total
            rows.append({"SKU": sku, "Product": group["Product"].iloc[0], "Category": group["Category"].iloc[0],
                         "Method": method, "MAE": float(np.mean(np.abs(error))),
                         "RMSE": float(np.sqrt(np.mean(np.square(error)))), "MAPE": mape,
                         "Raw MAPE": raw, "R2": r2, "Validation Observations": len(actual),
                         "Zero Actual Count": int((~nonzero).sum()),
                         "MAPE Status": (f"Adjusted denominator floor: {config.mape_denominator_floor}"
                             if config.mape_zero_policy == "denominator_floor" else
                             "Defined" if nonzero.all() else "Undefined: zero actual demand")})
    return pd.DataFrame(rows, columns=METRIC_COLUMNS)


def run_sku_forecasting(
    transactions: pd.DataFrame | None = None, *, mapping: pd.DataFrame | None = None,
    config: ForecastConfig | None = None, coverage_end: str | pd.Timestamp | None = None,
    confirmed_periods: pd.PeriodIndex | None = None,
    retain_history: bool = True,
) -> dict[str, pd.DataFrame]:
    config = config or ForecastConfig()
    config.validate()
    default_data = transactions is None
    transactions = load_transactions() if transactions is None else transactions
    inventory_review = pd.DataFrame()
    if default_data and mapping is None:
        from active_inventory import build_active_mapping
        mapping, inventory_review = build_active_mapping(transactions)
    coverage_end = coverage_end if coverage_end is not None else pd.to_datetime(transactions["order_date"]).max()
    # Assess all validated categories before any restricted SKU computation.
    # The full transaction input is retained elsewhere for descriptive work.
    category_eligibility = build_category_eligibility(
        transactions, coverage_end=coverage_end
    )
    selected_category_ids = selected_categories(category_eligibility)
    # Expand calendars only for mapped candidates, but retain every source key
    # in the exclusion report and preserve the full export's coverage boundary.
    history_source = transactions
    if mapping is not None:
        mapping = validate_mapping(mapping)
        candidates = mapping.loc[mapping["active"] & mapping["category_active"] &
                                 (mapping["client_approved"] | mapping["catalog_active"]) &
                                 mapping["Category"].astype("string").isin(selected_category_ids), "product_key"]
        columns = [c for c in (*REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN) if c in transactions]
        history_source = transactions.loc[transactions["product_key"].astype("string").isin(candidates), columns]
    history = prepare_sku_history(
        history_source, config, coverage_end=coverage_end, confirmed_periods=confirmed_periods
    )
    results = {
        "forecasting_dataset": history, "sku_dataset": pd.DataFrame(columns=HISTORY_COLUMNS),
        "validation_detail": pd.DataFrame(columns=DETAIL_COLUMNS),
        "category_validation_detail": pd.DataFrame(columns=CATEGORY_VALIDATION_COLUMNS),
        "validation_metrics": pd.DataFrame(columns=METRIC_COLUMNS),
        "best_methods": pd.DataFrame(columns=METRIC_COLUMNS),
        "forecast_output": pd.DataFrame(columns=FORECAST_COLUMNS),
        "product_forecast": pd.DataFrame(columns=["Product", "Category", "Time", "Forecast"]),
        "category_forecast": pd.DataFrame(columns=["Category", "Time", "Forecast"]),
        "category_eligibility": pd.DataFrame(),
        "parameter_search": pd.DataFrame(columns=["SKU", "Method", "MA Window", "ES Alpha", "RMSE", "MAE"]),
        "methodology": pd.DataFrame([{"Parameter": k, "Value": str(v)} for k, v in asdict(config).items()]),
        "inventory_review": inventory_review,
    }
    results["category_eligibility"] = category_eligibility
    keys = mapping_template(transactions).rename(columns={"product_key": "Product Key"})[
        ["Product Key", "SKU", "Product", "Category"]
    ]
    eligibility = keys.rename(columns={"SKU": "Source SKU"})
    if mapping is None:
        eligibility["SKU"] = pd.NA
        eligibility["Eligible"] = False
        eligibility["Reason"] = "Client-approved SKU/category mapping required"
        results["eligibility"] = eligibility
    else:
        approved = validate_mapping(mapping)
        source_keys = set(transactions["product_key"].astype("string"))
        if not set(approved["product_key"]).issubset(source_keys):
            raise ValueError("Mapping contains product keys absent from the ETL handoff")
        eligibility = eligibility.merge(
            approved.rename(columns={"product_key": "Product Key", "Product": "Mapped Product", "Category": "Mapped Category"}),
            on="Product Key", how="left", validate="one_to_one",
        )
        eligibility["Reason"] = np.select(
            [eligibility["SKU"].isna(), ~(eligibility["client_approved"].eq(True) | eligibility["catalog_active"].eq(True)),
             ~eligibility["category_active"].eq(True), ~eligibility["active"].eq(True),
             ~eligibility["Mapped Category"].astype("string").isin(selected_category_ids),
             ~eligibility["Product Key"].isin(history["Product Key"])],
            ["Missing SKU mapping", "Not client-approved", "Inactive category", "Inactive SKU",
             "Outside selected Top 3 eligible category scope", "No complete history"],
            default="Eligible",
        )
        eligibility["Eligible"] = eligibility["Reason"].eq("Eligible")
        eligible_map = eligibility.loc[eligibility["Eligible"], ["Product Key", "SKU", "Mapped Product", "Mapped Category"]]
        mapped = history.drop(columns=["SKU", "Product", "Category"]).merge(eligible_map, on="Product Key", validate="many_to_one")
        mapped = mapped.rename(columns={"Mapped Product": "Product", "Mapped Category": "Category"})
        sku_data = mapped.groupby(["SKU", "Product", "Category", "Time"], sort=True).agg(
            Demand=("Demand", "sum"), Revenue=("Revenue", "sum"), Observed=("Observed", "any")
        ).reset_index()
        if retain_history:
            results["sku_dataset"] = sku_data
        else:
            results.pop("forecasting_dataset", None)
            results.pop("sku_dataset", None)
            del history
        del mapped
        details, forecasts, winners, searches, metric_parts = [], [], [], [], []
        for sku, data in sku_data.groupby("SKU", sort=True):
            data = data.sort_values("Time").reset_index(drop=True)
            detail = backtest_sku(data, config)
            if detail.empty:
                selected = eligibility["SKU"].eq(sku)
                eligibility.loc[selected, "Eligible"] = False
                eligibility.loc[selected, "Reason"] = "Insufficient history for training and holdout horizon"
                continue
            details.append(detail)
            metrics = sku_metrics(detail, config)
            metric_parts.append(metrics)
            winner = select_best_forecast_method(metrics, primary_metric=config.primary_metric, secondary_metric=config.secondary_metric)
            if config.mape_zero_policy == "denominator_floor":
                winner["Selection Basis"] = "Adjusted MAPE, RMSE"
            winners.append(winner)
            window, alpha, search = tune_parameters(data, config)
            searches.append(search.assign(SKU=sku))
            method = winner["Method"].iloc[0]
            forecast = _predict(data, method, config, window, alpha, config.horizon)
            forecast["SKU"] = sku
            forecast["Product"] = data["Product"].iloc[0]
            forecast["MA Window"] = window if method == "Moving Average" else np.nan
            forecast["ES Alpha"] = alpha if method == "Exponential Smoothing" else np.nan
            for metric in ("MAE", "RMSE", "MAPE", "Raw MAPE", "MAPE Status", "Selection Basis", "R2"):
                forecast[metric] = winner[metric].iloc[0]
            forecasts.append(forecast)
        results["eligibility"] = eligibility
        if details:
            results["validation_detail"] = pd.concat(details, ignore_index=True)
            results["category_validation_detail"] = (
                results["validation_detail"]
                .groupby(["Category", "Time", "Method"], as_index=False)[["Actual", "Forecast"]]
                .sum()
            )[CATEGORY_VALIDATION_COLUMNS]
            results["validation_metrics"] = pd.concat(metric_parts, ignore_index=True)[METRIC_COLUMNS]
            results["best_methods"] = pd.concat(winners, ignore_index=True)[METRIC_COLUMNS + ["Selection Basis"]]
            results["parameter_search"] = pd.concat(searches, ignore_index=True)
            output = pd.concat(forecasts, ignore_index=True)[FORECAST_COLUMNS]
            output["Forecast"] = output["Forecast"].apply(lambda v: 0.0 if abs(float(v)) < 1e-6 else float(v))
            results["forecast_output"] = output
            results["product_forecast"] = output.groupby(["Product", "Category", "Time"], as_index=False)["Forecast"].sum()
            results["category_forecast"] = output.groupby(["Category", "Time"], as_index=False)["Forecast"].sum()
    output = results["forecast_output"]
    results["selection_status"] = pd.DataFrame([{
        "Status": "Ready" if not output.empty else "No eligible SKU forecasts",
        "Forecast SKU Count": output["SKU"].nunique(),
        "Selected Category Count": len(selected_category_ids),
        "Selected Categories": ", ".join(sorted(selected_category_ids)),
        "Methodology Status": "TA constraints with documented team implementation decisions",
        "Approval Reference": config.approval_reference,
        "History Coverage End": coverage_end,
        "Training Calendar Coverage": (
            "Confirmed periods supplied" if confirmed_periods is not None else "Assumed continuity; not independently confirmed"
        ),
        "Forecast End": output["Time"].max() if not output.empty else pd.NaT,
        "Historical Only": bool(not output.empty and output["Time"].max().normalize() < pd.Timestamp.today().normalize()),
    }])
    if not retain_history:
        results.pop("forecasting_dataset", None)
        results.pop("sku_dataset", None)
    return results
