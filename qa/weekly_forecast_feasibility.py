"""Pair a provisional one-week model against seven summed daily predictions."""
from dataclasses import asdict, dataclass
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from etl import load_prepared_transactions
from methodology_config import ForecastConfig
from qa.historical_forecast_evaluation import evaluate_series, summarize
from sku_forecasting import prepare_sku_history


@dataclass(frozen=True)
class WeeklyExperimentConfig(ForecastConfig):
    # Only the offline experiment uses W. Operational ForecastConfig still rejects W.
    frequency: str = "W"
    horizon: int = 1
    ma_windows: tuple[int, ...] = (2, 3, 6, 12)
    approval_reference: str = "Exploratory weekly evaluation; TA approval pending"

    def validate(self):
        if self.frequency != "W" or self.horizon != 1:
            raise ValueError("The weekly experiment uses one Monday-through-Sunday target")
        ForecastConfig(**(asdict(self) | {"frequency": "M"})).validate()


def paired_results(history, daily_targets, config):
    """Score the same product-weeks for both fitting frequencies."""
    groups = {key: group.assign(SKU=str(key)).reset_index(drop=True)
              for key, group in history.groupby("Product Key")}
    keys = ["cutoff", "product_key"]
    weekly = []
    for cutoff, key in daily_targets[keys].drop_duplicates().itertuples(index=False, name=None):
        if key not in groups:
            continue
        result = evaluate_series(groups[key], cutoff, config)
        if result is not None:
            weekly.append(result.assign(product_key=key))
    if not weekly:
        raise ValueError("No paired independent weekly forecasts have adequate history")
    independent = pd.concat(weekly, ignore_index=True)
    shared = independent.merge(daily_targets, on=[*keys, "model"], how="inner", validate="one_to_many")
    np.testing.assert_allclose(shared.actual, shared.actual_7d)
    assert shared.forecast_date.eq(shared.cutoff + pd.Timedelta(days=1)).all()
    fields = ["cohort", *keys, "model", "actual", "prediction", "selected_method", "ma_window", "es_alpha"]
    provisional = shared[fields].assign(frequency="Independent weekly")
    daily = shared[["cohort", *keys, "model", "actual", "predicted_7d",
                    "daily_selected_method", "daily_ma_window", "daily_es_alpha"]].rename(
        columns={"predicted_7d": "prediction", "daily_selected_method": "selected_method",
                 "daily_ma_window": "ma_window", "daily_es_alpha": "es_alpha"}
    ).assign(frequency="Summed daily")
    return pd.concat([provisional, daily], ignore_index=True)


def main():
    qa = ROOT / ".artifacts" / "historical_forecast"
    output = qa / "exploratory-weekly-paired-v1"
    output.mkdir(parents=True, exist_ok=False)
    target = pd.read_csv(qa / "half-year-v1" / "private_product_weeks.csv",
                         parse_dates=["cutoff"]).rename(
        columns={"selected_method": "daily_selected_method", "ma_window": "daily_ma_window",
                 "es_alpha": "daily_es_alpha"}
    )
    config = WeeklyExperimentConfig()
    config.validate()
    tx = load_prepared_transactions()
    dates = pd.to_datetime(tx.order_date).dt.normalize()
    first = dates.min().to_period("W")
    if dates.min() != first.start_time:
        first += 1
    end = dates.max().to_period("W").end_time.normalize()
    if dates.max() < end:
        end -= pd.Timedelta(days=7)
    scoped = tx.loc[dates.between(first.start_time, end) & tx.product_key.isin(target.product_key)]
    history = prepare_sku_history(scoped, config, coverage_end=end)
    rows = paired_results(history, target, config)
    rows.to_csv(output / "private_weekly_pairs.csv", index=False)
    metrics = pd.concat([summarize(group).assign(frequency=name)
                         for name, group in rows.groupby("frequency")], ignore_index=True)
    metrics.to_csv(output / "aggregate_paired_weekly_metrics.csv", index=False)
    totals = rows.groupby(["cohort", "frequency"]).cutoff.nunique()
    print(totals.rename("paired_cutoffs").to_string(), flush=True)


if __name__ == "__main__":
    main()
