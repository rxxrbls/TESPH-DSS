"""Presentation-only dataset readiness, independent of operational eligibility."""


def stock_dataset_ready(metadata: dict | None) -> bool:
    """Active structurally validated stock is available for historical analysis.

    Physical sellability, downstream readiness and date alignment are separate
    checks; this predicate must not be used to authorize purchasing.
    """
    return bool(metadata and metadata.get('validation_status') == 'validated'
                and metadata.get('is_active', True))


def dataset_status(ready: bool, review_pending: bool = False) -> str:
    return 'Ready' if ready else 'Needs Review' if review_pending else 'Not Uploaded'


def refund_dataset_status(summary: dict | None, upload_selected: bool = False) -> str:
    """Keep the evidence store's review decision, including partial evidence."""
    return summary['status'] if summary else dataset_status(False, upload_selected)
