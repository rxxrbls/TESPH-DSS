"""Offline retrospective forecasts. Client-level artifacts are kept under .artifacts."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytics_calculations import prepare_transactions
from category_scope import build_category_eligibility, selected_categories
from etl import load_final_table, load_prepared_transactions
from etl_config import InventoryConfig
from etl_inventory import build_inventory_crosswalk, load_current_inventory
from forecasting_calculations import select_best_forecast_method
from methodology_config import ForecastConfig
from prescriptive_pipeline import build_sku_mapping_from_stock_upload
from sales_processing import sales_line_facts
from sku_forecasting import METHODS, _predict, backtest_sku, prepare_sku_history, sku_metrics, tune_parameters

BASELINE_RUN = "37589497-2e8b-43b1-9ab1-a10e43520f7c"
HISTORICAL_SAMPLE_SIZE = 48
SELECTION = "Selected by prior validation"
BENCHMARK = "Zero-demand benchmark"


def choose_cutoffs(recorded_dates, minimum_history_days, horizon=7):
    """First Sunday per half-year with seven following account-recorded days."""
    dates = pd.DatetimeIndex(recorded_dates).dropna().normalize().unique().sort_values()
    if dates.empty:
        return []
    available = set(dates)
    selected = {}
    for cutoff in pd.date_range(dates[0] + pd.Timedelta(days=minimum_history_days - 1),
                                dates[-1] - pd.Timedelta(days=horizon), freq="W-SUN"):
        target = pd.date_range(cutoff + pd.Timedelta(days=1), periods=horizon)
        if set(target).issubset(available):
            selected.setdefault((cutoff.year, (cutoff.month - 1) // 6 + 1), cutoff)
    return list(selected.values())


def evaluate_series(history, cutoff, config):
    """Train, tune and select with a prefix. Join outer actuals only afterward."""
    cutoff = pd.Timestamp(cutoff).normalize()
    period = cutoff.to_period(config.frequency)
    if cutoff != period.end_time.normalize():
        raise ValueError("Training cutoff must end a complete evaluation period")
    day = pd.to_datetime(history["Time"])
    train = history.loc[day.le(cutoff)].reset_index(drop=True)
    if len(train) < config.minimum_training_periods + config.horizon:
        return None
    if train["Time"].iloc[-1] != period.start_time:
        raise ValueError("Training must end at the declared cutoff")
    validation = backtest_sku(train, config)
    if validation.empty or validation.Time.max() > cutoff:
        raise AssertionError("Selection holdouts must be inside the training prefix")
    metrics = sku_metrics(validation, config)
    winner = select_best_forecast_method(
        metrics, primary_metric=config.primary_metric, secondary_metric=config.secondary_metric
    ).iloc[0]
    window, alpha, _ = tune_parameters(train, config)
    predictions = []
    for method in METHODS:
        prediction = _predict(train, method, config, window, alpha, config.horizon)
        predictions.append(pd.DataFrame({
            "forecast_date": prediction["Time"],
            "prediction": prediction["Forecast"].where(prediction["Forecast"].abs().ge(1e-6), 0.0),
            "model": method,
            "ma_window": window if method == "Moving Average" else np.nan,
            "es_alpha": alpha if method == "Exponential Smoothing" else np.nan,
        }))
    rows = pd.concat(predictions, ignore_index=True)
    selected = rows.loc[rows.model.eq(winner.Method)].assign(model=SELECTION)
    benchmark = predictions[0].assign(prediction=0.0, model=BENCHMARK, ma_window=np.nan, es_alpha=np.nan)
    rows = pd.concat([rows, selected, benchmark], ignore_index=True)
    actual = history.loc[day.gt(cutoff), ["Time", "Demand"]].head(config.horizon)
    expected_dates = pd.period_range(period + 1, periods=config.horizon).to_timestamp()
    if not np.array_equal(actual.Time.to_numpy(), expected_dates.to_numpy()):
        raise ValueError("Outer targets must match all forecast dates")
    rows = rows.merge(actual.rename(columns={"Time": "forecast_date", "Demand": "actual"}),
                      on="forecast_date", how="left", validate="many_to_one")
    if rows["actual"].isna().any():
        raise ValueError("Forecast dates must match recorded outer targets")
    return rows.assign(cutoff=cutoff, selected_method=winner.Method,
                       selection_adjusted_mape=winner.MAPE, selection_rmse=winner.RMSE)


def metrics_for(rows):
    error = rows.prediction - rows.actual
    has_zero = rows.actual.eq(0).any()
    positive = rows.actual.gt(0)
    return {
        "observations": len(rows), "actual_units": rows.actual.sum(),
        "predicted_units": rows.prediction.sum(),
        "positive_actual": int(rows.actual.gt(0).sum()),
        "positive_forecast": int(rows.prediction.gt(0).sum()),
        "zero_forecast": int(rows.prediction.eq(0).sum()),
        "mae": error.abs().mean(), "rmse": np.sqrt(error.pow(2).mean()),
        "adjusted_mape": 100 * (error.abs() / rows.actual.clip(lower=1)).mean(),
        "raw_mape": 100 * (error.abs() / rows.actual).mean() if len(rows) and not has_zero else np.nan,
        "raw_mape_status": "No observations" if rows.empty else "Undefined: zero actual" if has_zero else "Defined",
        "bias": error.mean(), "underforecast": int(error.lt(-1e-9).sum()),
        "overforecast": int(error.gt(1e-9).sum()),
        "positive_underforecast_rate": 100 * error[positive].lt(-1e-9).mean(),
    }


def summarize(rows):
    summaries = []
    for (cohort, model), group in rows.groupby(["cohort", "model"]):
        for label, subset in [("all", group), ("positive", group.loc[group.actual.gt(0)]),
                              ("zero", group.loc[group.actual.eq(0)])]:
            summaries.append({"cohort": cohort, "model": model, "actual_segment": label,
                              **metrics_for(subset)})
    return pd.DataFrame(summaries)


def checksum(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-label", default="half-year-v1",
                        help="New subdirectory name inside the ignored historical evaluation directory")
    args = parser.parse_args()
    if not args.artifact_label or Path(args.artifact_label).name != args.artifact_label or args.artifact_label in {".", ".."}:
        parser.error("artifact label must be a single directory name")
    out = ROOT / ".artifacts" / "historical_forecast" / args.artifact_label
    out.mkdir(parents=True, exist_ok=False)
    prior = ROOT / ".artifacts" / "supabase_qa" / BASELINE_RUN
    manifest = json.loads((prior / "local_manifest.json").read_text(encoding="utf-8"))
    protected = {ROOT / name: digest for name, digest in manifest["source_and_governed_file_hashes"].items()}
    prior_hashes = {p: checksum(p) for p in prior.iterdir() if p.is_file()}
    assert all(checksum(path) == digest for path, digest in protected.items())
    assert all(prior_hashes[prior / (name + ".csv")] == digest
               for name, digest in manifest["file_sha256"].items())

    config = ForecastConfig()
    tx = load_prepared_transactions()
    prepared = prepare_transactions(tx)
    dates = prepared.Time.dt.normalize()
    facts = sales_line_facts(tx)
    np.testing.assert_array_equal(prepared["Gross Demand"], facts["Actual Sales Quantity"])
    assert (int(facts["Actual Sales Quantity"].gt(0).sum()), facts["Actual Sales Quantity"].sum()) == (196013, 637356)
    source_daily = prepared.assign(Time=dates).groupby(["Product Key", "Time"])["Gross Demand"].sum()
    end = dates.max()
    inv = InventoryConfig(stock_as_of=pd.Timestamp("2026-09-09").date(), stock_definition_confirmed=True)
    crosswalk = build_inventory_crosswalk(load_current_inventory(inv), load_final_table("dim_product"), inv)
    mapping, _ = build_sku_mapping_from_stock_upload(tx, crosswalk, stock_as_of=inv.stock_as_of, as_of=inv.stock_as_of)
    official_categories = selected_categories(build_category_eligibility(tx, coverage_end=end))
    candidates = mapping.loc[mapping.active & mapping.category_active
                             & (mapping.client_approved | mapping.catalog_active)
                             & mapping.Category.isin(official_categories)].set_index("product_key")
    assert candidates.index.is_unique and candidates.SKU.is_unique
    history = prepare_sku_history(tx, config, coverage_end=end)
    histories = {key: frame.assign(SKU=str(key)).reset_index(drop=True)
                 for key, frame in history.groupby("Product Key", sort=False)}
    for key, frame in histories.items():
        expected = source_daily.loc[key].reindex(frame.Time).fillna(0)
        np.testing.assert_array_equal(frame.Demand, expected)
    minimum = config.minimum_training_periods + config.horizon
    cohort = {key for key in candidates.index if key in histories and len(histories[key]) >= minimum}
    short_lengths = sorted(len(histories[key]) for key in candidates.index if key in histories and key not in cohort)
    candidate_rows = sum(len(histories[key]) for key in candidates.index if key in histories)
    official_rows = sum(len(histories[key]) for key in cohort)
    assert len(cohort) == 480 and (candidate_rows, official_rows) == (693257, 693241)
    assert all(histories[key].Category.iloc[0] == candidates.loc[key, "Category"] for key in cohort)

    cutoffs = choose_cutoffs(dates, minimum, config.horizon)
    rows, windows = [], []
    available = pd.DatetimeIndex(dates.unique())
    stable_order = sorted(histories, key=lambda key: (sha256(str(key).encode()).hexdigest(), str(key)))
    for cutoff in cutoffs:
        eligible_categories = selected_categories(build_category_eligibility(tx.loc[dates.le(cutoff)], coverage_end=cutoff))
        eligible = [
            key for key in stable_order
            if histories[key].Category.iloc[0] in eligible_categories
            and (cutoff - histories[key].Time.iloc[0]).days + 1 >= minimum
        ]
        groups = {"mapped-480": set(eligible) & cohort,
                  "stock-independent-sample": set(eligible[:HISTORICAL_SAMPLE_SIZE])}
        target_days = pd.date_range(cutoff + pd.Timedelta(days=1), periods=config.horizon)
        for label, keys in groups.items():
            positive = sum(histories[key].loc[histories[key].Time.isin(target_days), "Demand"].sum() > 0 for key in keys)
            windows.append({"cutoff": cutoff, "cohort": label, "products": len(keys),
                            "positive_product_weeks": positive,
                            "source_recorded_target_days": len(available.intersection(target_days)),
                            "selected_categories": len(eligible_categories)})
        for key in sorted(set.union(*groups.values())):
            result = evaluate_series(histories[key], cutoff, config)
            assert result is not None
            for label, keys in groups.items():
                if key in keys:
                    sku = candidates.loc[key, "SKU"] if label == "mapped-480" else pd.NA
                    rows.append(result.assign(cohort=label, product_key=key, analysis_sku=sku))
        print(f"{cutoff.date()}: mapped {len(groups['mapped-480'])}, stock-independent {len(groups['stock-independent-sample'])}", flush=True)
    daily = pd.concat(rows, ignore_index=True)
    daily["actual_positive"] = daily.actual.gt(0)
    daily["forecast_positive"] = daily.prediction.gt(0)
    daily["error"] = daily.prediction - daily.actual
    daily.to_csv(out / "private_daily_observations.csv", index=False)
    keys = ["cohort", "cutoff", "product_key", "analysis_sku", "model"]
    daily["abs_error"] = daily.error.abs()
    daily["sq_error"] = daily.error.pow(2)
    daily["adj_ratio"] = daily.abs_error / daily.actual.clip(lower=1)
    weekly = daily.groupby(keys, dropna=False).agg(
        forecast_start=("forecast_date", "min"), forecast_end=("forecast_date", "max"),
        actual_7d=("actual", "sum"), predicted_7d=("prediction", "sum"),
        mae=("abs_error", "mean"), mse=("sq_error", "mean"), adjusted_ratio=("adj_ratio", "mean"),
        bias=("error", "mean"), selected_method=("selected_method", "first"),
        ma_window=("ma_window", "first"), es_alpha=("es_alpha", "first"),
        selection_adjusted_mape=("selection_adjusted_mape", "first"), selection_rmse=("selection_rmse", "first"),
    ).reset_index()
    weekly["rmse"] = np.sqrt(weekly.pop("mse"))
    weekly["adjusted_mape"] = 100 * weekly.pop("adjusted_ratio")
    weekly["actual_positive"] = weekly.actual_7d.gt(0)
    weekly["forecast_positive"] = weekly.predicted_7d.gt(0)
    weekly["week_error"] = weekly.predicted_7d - weekly.actual_7d
    weekly["direction"] = np.select(
        [weekly.week_error.lt(-1e-9), weekly.week_error.gt(1e-9)], ["under", "over"], default="matched"
    )
    weekly.to_csv(out / "private_product_weeks.csv", index=False)
    windows = pd.DataFrame(windows)
    windows.to_csv(out / "cutoffs.csv", index=False)
    summary = summarize(daily)
    summary.to_csv(out / "aggregate_daily_metrics.csv", index=False)
    summarize(weekly.rename(columns={"actual_7d": "actual", "predicted_7d": "prediction"})).to_csv(
        out / "aggregate_weekly_metrics.csv", index=False
    )
    methods = weekly.loc[weekly.model.eq(SELECTION)].groupby(["cohort", "selected_method"]).size()
    methods.rename("product_weeks").to_csv(out / "selection_counts.csv")
    assert all(checksum(path) == digest for path, digest in {**protected, **prior_hashes}.items())
    (out / "verification.json").write_text(json.dumps({
        "baseline_run": BASELINE_RUN, "official_candidate_days": candidate_rows,
        "eligible_model_days": official_rows, "insufficient_history_lengths": short_lengths,
        "archive_months": dates.dt.to_period("M").nunique(),
        "days_without_account_rows": len(pd.date_range(dates.min(), end).difference(available)),
        "scope": "exploratory retrospective; account-observed target days; cutoff-level statuses and availability unverified",
    }, indent=2), encoding="utf-8")
    print(f"Validation outputs saved below {out.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
