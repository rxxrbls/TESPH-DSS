"""Exploratory, one-month demand evaluation. Does not publish official forecasts."""
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from category_scope import build_category_eligibility, selected_categories
from etl import load_prepared_transactions
from methodology_config import ForecastConfig
from qa.historical_forecast_evaluation import evaluate_series, summarize
from sku_forecasting import prepare_sku_history


def complete_calendar(dates):
    dates = pd.DatetimeIndex(dates).normalize()
    if dates.empty or dates.hasnans:
        raise ValueError("Monthly evaluation needs valid source dates")
    start, end = dates.min(), dates.max()
    first, last = start.to_period("M"), end.to_period("M")
    if start != first.start_time:
        first += 1
    if end != last.end_time.normalize():
        last -= 1
    periods = pd.period_range(first, last, freq="M")
    if not periods.isin(dates.to_period("M")).all():
        raise ValueError("Account-level monthly evidence contains a gap")
    return periods


def main():
    output = ROOT / ".artifacts" / "historical_forecast" / "exploratory-monthly-all-v1"
    output.mkdir(parents=True, exist_ok=False)
    tx = load_prepared_transactions()
    dates = pd.to_datetime(tx.order_date).dt.normalize()
    periods = complete_calendar(dates)
    end = periods[-1].end_time.normalize()
    tx_complete = tx.loc[dates.between(periods[0].start_time, end)]
    # Intentional experiment: one monthly target. Daily production config stays intact.
    config = ForecastConfig(frequency="M", horizon=1,
                            approval_reference="Exploratory monthly evaluation; TA approval pending")
    config.validate()
    history = prepare_sku_history(tx_complete, config, coverage_end=end)
    groups = {key: frame.assign(SKU=str(key)).reset_index(drop=True) for key, frame in history.groupby("Product Key")}
    ordered = sorted(groups)
    rows, cutoffs = [], []
    for cutoff_period in periods[:-1]:
        if cutoff_period.month not in (6, 12):
            continue
        cutoff = cutoff_period.end_time.normalize()
        if cutoff_period.ordinal - periods[0].ordinal + 1 < config.minimum_training_periods + config.horizon:
            continue
        categories = selected_categories(build_category_eligibility(tx.loc[dates.le(cutoff)], coverage_end=cutoff))
        available = [key for key in ordered if groups[key].Category.iloc[0] in categories
                     and cutoff_period.ordinal - groups[key].Time.iloc[0].to_period("M").ordinal + 1
                     >= config.minimum_training_periods + config.horizon]
        cutoffs.append({"cutoff": cutoff, "target_month": str(cutoff_period + 1), "products": len(available)})
        for key in available:
            result = evaluate_series(groups[key], cutoff, config)
            rows.append(result.assign(cohort="stock-independent monthly evaluation", product_key=key))
    if not rows:
        raise ValueError("No sample has enough monthly history and an observed following month")
    details = pd.concat(rows, ignore_index=True)
    details.to_csv(output / "private_product_months.csv", index=False)
    summary = summarize(details)
    summary.to_csv(output / "aggregate_monthly_metrics.csv", index=False)
    pd.DataFrame(cutoffs).to_csv(output / "cutoffs.csv", index=False)
    print(pd.DataFrame(cutoffs).to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
