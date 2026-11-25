"""Read-only reconciliation of raw Shopee workbooks to the active baseline."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from etl import extract_file, transform_transactions
from etl_config import FINAL_SCHEMAS
from final_etl_handoff import build_star_schema_tables


REPORT = ROOT / "stage_b_checkpoints" / "historical_provenance_20261112.json"


def row_signatures(frame: pd.DataFrame, columns: list[str]) -> pd.Series:
    """Hash all governed fields after harmless representation normalization."""
    normalized = frame[columns].copy()
    for column in columns:
        normalized[column] = (
            normalized[column]
            .astype("string")
            .fillna("<TESPH:missing>")
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )
    return pd.util.hash_pandas_object(normalized, index=False).astype("uint64")


def main() -> None:
    files = sorted(
        path for path in (ROOT / "raw_data").glob("**/*.xlsx")
        if "current_stock" not in path.parts
    )
    included: list[dict[str, object]] = []
    excluded: list[dict[str, str]] = []
    frames: list[pd.DataFrame] = []
    for path in files:
        try:
            raw = extract_file(path)
            raw["source_file"] = path.name
            raw["source_folder"] = path.parent.name
            prepared = build_star_schema_tables(transform_transactions(raw))["prepared_transactions"]
            frames.append(prepared)
            included.append({"file": str(path.relative_to(ROOT)), "rows": len(raw)})
        except Exception as exc:  # Empty historical exports are excluded by policy.
            excluded.append({"file": str(path.relative_to(ROOT)), "reason": f"{type(exc).__name__}: {exc}"})

    raw_rows = sum(int(item["rows"]) for item in included)
    reconstructed_before_dedup = pd.concat(frames, ignore_index=True)
    reconstructed = reconstructed_before_dedup.drop_duplicates(ignore_index=True)
    baseline = pd.read_csv(ROOT / "final_outputs" / "prepared_transactions.csv", low_memory=False)
    columns = list(FINAL_SCHEMAS["prepared_transactions"])
    candidate_signatures = row_signatures(reconstructed, columns)
    baseline_signatures = row_signatures(baseline, columns)
    candidate_counter = Counter(candidate_signatures.tolist())
    baseline_counter = Counter(baseline_signatures.tolist())
    candidate_only = sum((candidate_counter - baseline_counter).values())
    baseline_only = sum((baseline_counter - candidate_counter).values())
    report = {
        "raw_workbooks_found": len(files),
        "included_workbooks": len(included),
        "excluded_workbooks": excluded,
        "raw_rows": raw_rows,
        "rows_before_exact_deduplication": len(reconstructed_before_dedup),
        "exact_duplicates_removed": len(reconstructed_before_dedup) - len(reconstructed),
        "reconstructed_rows": len(reconstructed),
        "baseline_rows": len(baseline),
        "canonical_row_fingerprint_only_reconstructed": candidate_only,
        "canonical_row_fingerprint_only_baseline": baseline_only,
        "reconstructed_date_range": [
            str(pd.to_datetime(reconstructed["order_date"]).min().date()),
            str(pd.to_datetime(reconstructed["order_date"]).max().date()),
        ],
        "baseline_date_range": [
            str(pd.to_datetime(baseline["order_date"]).min().date()),
            str(pd.to_datetime(baseline["order_date"]).max().date()),
        ],
        "reconstructed_product_keys": int(reconstructed["product_key"].nunique()),
        "baseline_product_keys": int(baseline["product_key"].nunique()),
        "reconstructed_year_counts": {
            str(year): int(count)
            for year, count in reconstructed["order_year"].value_counts().sort_index().items()
        },
        "included_file_rows": included,
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
