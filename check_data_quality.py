"""Check actual data quality in prepared_transactions."""
import sqlite3
import pandas as pd
from etl_config import RUNTIME_DB_PATH

with sqlite3.connect(str(RUNTIME_DB_PATH)) as conn:
    df = pd.read_sql("SELECT product_key, final_base_product_name, final_category, order_date, is_completed, is_cancelled, is_returned FROM prepared_transactions LIMIT 5", conn)
    print("Sample rows:")
    print(df.to_string())
    
    # Check nulls in key columns
    df_all = pd.read_sql("SELECT product_key, final_base_product_name, final_category, order_date FROM prepared_transactions", conn)
    print(f"\nTotal rows: {len(df_all)}")
    for col in ["product_key", "final_base_product_name", "final_category", "order_date"]:
        null_count = df_all[col].isna().sum()
        print(f"  {col}: {null_count} nulls out of {len(df_all)}")
    
    print("\nDistinct final_category values:")
    print(df_all["final_category"].value_counts(dropna=False).head(10))
