"""Integration adapter shared by upload callbacks and backend sales ingestion."""
from pathlib import Path

import pandas as pd
from etl_config import RUNTIME_DB_PATH
from methodology_config import REPLENISHMENT_CONFIG
import prescriptive_pipeline
from return_refund_store import load_evidence, refresh_batch, invalidate_outputs
from three_criterion_mca import Coverage, CRITERIA, evaluate_requests


def review_path(transaction_db=RUNTIME_DB_PATH):
    return Path(transaction_db).with_name(Path(transaction_db).stem + "_return_review.db")


def compute_connected_three_criterion_prescriptive(
    transactions, analytics, forecasts, stock, *, base_prescriptive=None, **kwargs
):
    """Recalculate from current inputs and persisted evidence, never packaged scores.

    base_prescriptive is accepted for older callers but cannot establish input
    provenance and is deliberately not reused.
    """
    if not analytics or "sales_velocity" not in analytics:
        from analytics_pipeline import run_analytics_pipeline
        analytics = run_analytics_pipeline(transactions)
    return refresh_connected(transactions, analytics, forecasts, stock, **kwargs)


def refresh_connected(transactions, analytics, forecasts, stock, *, snapshot=None,
                      coverage=None, batch_type="stock", store_path=None, **kwargs):
    path = review_path() if store_path is None else Path(store_path)
    existing = load_evidence(path)
    if existing is None and snapshot is None and coverage is not None:
        # Coverage dates alone cannot establish a new empty evidence snapshot.
        return prescriptive_pipeline.run_prescriptive_pipeline(transactions, analytics, forecasts, stock, **kwargs)
    if existing is None and coverage is None:
        # Missing coverage keeps MCA unavailable while risk/replenishment remain usable.
        return prescriptive_pipeline.run_prescriptive_pipeline(transactions, analytics, forecasts, stock, **kwargs)
    def calculate(records, policy):
        config = Coverage(**policy)
        result = prescriptive_pipeline.run_prescriptive_pipeline(
            transactions, analytics, forecasts, stock, mca_return_snapshot=records,
            mca_coverage=config, mca_period_start=config.order_start,
            mca_period_end=config.order_end, **kwargs)
        if "return_request_review" not in result:
            # The supported pipeline returns this audit table.  Keep older
            # adapters and narrow test doubles transactional too, deriving a
            # review from the supplied evidence where their source contract is
            # sufficient.  An explicitly empty schema is only a compatibility
            # fallback; it never supplies a return rate or changes MCA scores.
            try:
                safe_stock = prescriptive_pipeline._safe_inventory(
                    stock,
                    as_of=kwargs.get("as_of"),
                    max_stock_age_days=kwargs.get(
                        "max_stock_age_days",
                        REPLENISHMENT_CONFIG.max_stock_age_days,
                    ),
                )
                _, review = evaluate_requests(
                    transactions,
                    records,
                    safe_stock[["product_key", "SKU"]],
                    config,
                )
            except (KeyError, ValueError):
                review = pd.DataFrame(
                    columns=["Return ID", "product_key", "Return / Refund Status", "Review Decision", "Review Reason"]
                )
            result = dict(result)
            result["return_request_review"] = review
        return result
    try:
        return refresh_batch(path, batch_type=batch_type, snapshot=snapshot,
                             coverage=coverage, calculate=calculate)
    except ValueError as exc:
        if coverage is None and ("Forecast horizon must start" in str(exc) or "order-date endpoint" in str(exc)):
            # A new sales window cannot inherit an old coverage claim. Retain
            # evidence for review, invalidate old scores, and keep inventory usable.
            invalidate_outputs(path)
            result = prescriptive_pipeline.run_prescriptive_pipeline(
                transactions, analytics, forecasts, stock, **kwargs)
            result["mca_audit"]["Return Review Status"] = "Unavailable: reconfirm return/refund coverage for the active sales window"
            return result
        raise


def review_after_sales(transactions, transaction_db=RUNTIME_DB_PATH):
    """Recheck persisted requests after every accepted sales batch.

    Sales changes invalidate the stock crosswalk. Publish review with unavailable
    dependent rankings until stock is connected again, never stale prior scores.
    """
    path = review_path(transaction_db)
    if load_evidence(path) is None:
        return
    invalidate_outputs(path)
    from active_inventory import build_active_mapping
    mapping, _ = build_active_mapping(transactions)
    mapping = mapping.loc[mapping["SKU"].notna(), ["product_key", "SKU"]]
    def calculate(records, policy):
        audit, review = evaluate_requests(transactions, records, mapping, Coverage(**policy))
        audit["MCA Status"] = "Unavailable: refresh connected stock outputs after sales batch"
        return {"return_request_review": review, "mca_audit": audit,
                "mca_results": pd.DataFrame(columns=["SKU", *CRITERIA]),
                "recommendation_results": pd.DataFrame(),
                "risk_results": pd.DataFrame()}
    refresh_batch(path, batch_type="sales", calculate=calculate)


def save_return_evidence(transactions, snapshot, coverage, *, store_path=None):
    """Validate/persist request evidence independently of inventory and forecasts.

    Exact sales identities determine request decisions. Stock-linked rates and
    rankings remain unavailable until the connected pipeline can calculate them.
    The transactional store preserves previous evidence if validation fails.
    """
    if transactions is None or transactions.empty:
        raise ValueError("Process a Shopee sales transaction export first.")
    if not coverage.established:
        raise ValueError("Confirm the return/refund coverage before saving evidence.")
    path = review_path() if store_path is None else Path(store_path)
    def calculate(records, policy):
        mapping = pd.DataFrame(columns=["product_key", "SKU"])
        audit, review = evaluate_requests(transactions, records, mapping, Coverage(**policy))
        audit["MCA Status"] = "Unavailable: stock and forecast calculations pending"
        return {"return_request_review": review, "mca_audit": audit,
                "mca_results": pd.DataFrame(columns=["SKU", *CRITERIA]),
                "recommendation_results": pd.DataFrame(), "risk_results": pd.DataFrame()}
    return refresh_batch(path, batch_type="return_refund", snapshot=snapshot,
                         coverage=coverage, calculate=calculate)


def bundled_refund_inputs(*, using_bundled_baseline: bool) -> dict:
    """Use the documented historical coverage only for the bundled sales baseline."""
    if not using_bundled_baseline or load_evidence(review_path()) is not None:
        return {}
    source = Path(__file__).resolve().parent / "prepared_return_refund_backend.csv"
    if not source.is_file():
        return {}
    # GitHub source ZIPs can contain only the LFS pointer. An absent or
    # corrupt evidence payload cannot establish return/refund coverage.
    import logging
    try:
        from hashlib import sha256
        from three_criterion_mca import validate_snapshot
        # The historical confirmation applies to this original Git LFS object,
        # not an arbitrary partial CSV with the same name. Replacement exports
        # must be explicitly confirmed via Upload & Manage Data instead.
        expected_sha256 = "5c5b47ba3a7a0d3345d6163712ccebc90e239401a521de8afd70c93046a894b7"
        if sha256(source.read_bytes()).hexdigest() != expected_sha256:
            raise ValueError("Original bundled refund evidence is missing or differs from its recorded LFS hash")
        snapshot = validate_snapshot(pd.read_csv(source, dtype=str, keep_default_na=False))
        if snapshot.empty:
            raise ValueError("Bundled return evidence is empty")
    except (OSError, ValueError, pd.errors.ParserError):
        logging.getLogger(__name__).warning("Bundled return/refund evidence unavailable; MCA coverage is not established. Restore the original LFS object or upload confirmed evidence.")
        return {}
    # Client-confirmed boundaries are recorded in docs/return_refund_coverage_record.md.
    coverage = Coverage("2020-05-22", "2026-04-24", "2020-05-01", "2026-04-24",
                        "2026-10-15", "2026-10-16", established=True)
    return {"snapshot": snapshot,
            "coverage": coverage}
