"""Check prepared_transactions columns in DB for required analytics columns."""
import sqlite3
from etl_config import RUNTIME_DB_PATH

with sqlite3.connect(str(RUNTIME_DB_PATH)) as conn:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(prepared_transactions)").fetchall()]
    print("prepared_transactions ALL columns:")
    for c in cols:
        print(f"  {c!r}")
    
    # Check if required analytics source columns exist
    required = [
        "Order ID", "Order Status", "SKU Reference No.", "Product Name",
        "product_key", "final_base_product_name", "final_category",
        "order_date", "Quantity", "Returned quantity", "Deal Price",
        "Total Buyer Payment", "is_completed", "is_cancelled", "is_returned",
    ]
    print("\nRequired analytics columns check:")
    for c in required:
        status = "PRESENT" if c in cols else "MISSING"
        print(f"  {c!r}: {status}")
