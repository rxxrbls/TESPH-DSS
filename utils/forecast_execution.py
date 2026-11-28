"""Process-local serialization and content identity for expensive forecast work."""
from hashlib import sha256
from threading import RLock
import pandas as pd

# Shared by stock-linked and exploratory forecasting. This is intentionally one
# lock, not an unbounded dictionary of locks. Saved results are checked again
# after acquisition, and ordinary display operations never acquire it.
FORECAST_EXECUTION_LOCK = RLock()


def forecast_data_revision(transactions: pd.DataFrame) -> str:
    """Hash every relevant source row once per authoritative input revision.

    The ingestion dataset identifier deliberately excludes derived labels. This
    additional identity protects retrospective mappings, prices and variations
    when those fields are revised without adding/removing source lines.
    """
    from analytics_calculations import REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN
    columns = [c for c in (*REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN,
                          'Variation Name', 'standardized_variation_name', 'Date', 'Order Date',
                          'Order Creation Date', 'Order Created Time', 'Order Date/Time',
                          'Transaction Date', 'date', 'order_date_local', 'created_at', 'Time') if c in transactions]
    if not columns:
        columns = list(transactions.columns)
    frame = transactions.loc[:, columns]
    digest = sha256(pd.util.hash_pandas_object(frame, index=True).values.tobytes())
    digest.update(repr((tuple(columns), tuple(map(str, frame.dtypes)))).encode())
    return digest.hexdigest()
