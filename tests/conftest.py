"""Prevent UI/pipeline tests from reading or replacing the user's saved refund review."""
import pytest

@pytest.fixture(autouse=True)
def isolate_default_return_review(tmp_path, monkeypatch):
    import mca_refresh
    original = mca_refresh.review_path
    test_path = tmp_path / 'isolated-return-review.db'
    monkeypatch.setattr(mca_refresh, 'review_path',
        lambda transaction_db=None: test_path if transaction_db is None else original(transaction_db))
