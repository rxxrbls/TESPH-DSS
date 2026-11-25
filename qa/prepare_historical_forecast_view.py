"""Expose historical QA aggregates through a local pseudonymized review bundle."""
from pathlib import Path
import argparse
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from etl import load_prepared_transactions
from qa.historical_forecast_evaluation import summarize

PUBLIC_COLUMNS = ["cohort", "cutoff", "category", "evaluation_product", "forecast_date",
                  "model", "actual", "prediction", "selected_method", "ma_window", "es_alpha"]


def prepare_bundle(evaluation, products):
    categories = products[["product_key", "final_category"]].drop_duplicates()
    result = evaluation.merge(categories, on="product_key", how="left", validate="many_to_one")
    if result.final_category.isna().any():
        raise ValueError("An evaluation product has no verified category")
    labels = {key: f"Product {i:03d}" for i, key in enumerate(sorted(result.product_key.unique()), 1)}
    result["evaluation_product"] = result.product_key.map(labels)
    return result.rename(columns={"final_category": "category"})[PUBLIC_COLUMNS]


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("existing_evaluation", type=Path)
    args.add_argument("--output-label", default="viewer-v1",
                      help="New folder name under the ignored historical_forecast directory.")
    namespace = args.parse_args()
    if not re.fullmatch(r"viewer-[a-z0-9-]+", namespace.output_label):
        args.error("--output-label must start with 'viewer-' and use lowercase letters, digits or hyphens")
    out = ROOT / ".artifacts" / "historical_forecast" / namespace.output_label
    if out.exists():
        args.error(f"{namespace.output_label} already exists. Use a new output label.")
    # New derivatives only. The existing evaluation and validated QA package stay intact.
    daily = pd.read_csv(namespace.existing_evaluation / "private_daily_observations.csv")
    weekly = pd.read_csv(namespace.existing_evaluation / "private_product_weeks.csv").rename(
        columns={"actual_7d": "actual", "predicted_7d": "prediction"}
    )
    sanitized = prepare_bundle(daily, load_prepared_transactions())
    daily_metrics = summarize(sanitized)
    weekly_metrics = summarize(weekly)
    out.mkdir(parents=True, exist_ok=False)
    sanitized.to_csv(out / "pseudonymized_daily.csv", index=False)
    daily_metrics.to_csv(out / "enhanced_daily_metrics.csv", index=False)
    weekly_metrics.to_csv(out / "enhanced_weekly_metrics.csv", index=False)
    print(f"Prepared {len(sanitized):,} pseudonymized observations for local review.")


if __name__ == "__main__":
    main()
