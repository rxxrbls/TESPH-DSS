"""Reconcile user-supplied dashboard CSV exports with the active source data."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime_data_store import load_active_state
from analytics_pipeline import run_analytics_pipeline


def close(a, b):
    np.testing.assert_allclose(a, b, rtol=1e-9, atol=1e-8, equal_nan=True)


def read(path):
    frame = pd.read_csv(path)
    return frame.loc[:, ~frame.columns.str.startswith("Unnamed:")]


def audit(sales_path, categories_path, products_path):
    tx = load_active_state().transactions
    analytics = run_analytics_pipeline(tx)
    completed = tx.is_completed.astype(str).str.lower().isin(["true", "1"])
    returned = tx.is_returned.astype(str).str.lower().isin(["true", "1"])
    cancelled = tx.is_cancelled.astype(str).str.lower().isin(["true", "1"])
    demand = completed | returned
    quantity = pd.to_numeric(tx.Quantity)
    returns = pd.to_numeric(tx["Returned quantity"], errors="coerce").fillna(0)
    gross = pd.to_numeric(tx["Total Buyer Payment"]).where(completed, 0)
    net = gross * ((quantity-returns).clip(lower=0) / quantity.replace(0, np.nan)).fillna(0).clip(0, 1)
    source = pd.DataFrame({"Time":pd.to_datetime(tx.order_date).dt.to_period("M").dt.to_timestamp(),
        "Category":tx.final_category, "Product Key":tx.product_key, "Order ID":tx["Order ID"],
        "Gross Revenue":gross, "Net Revenue After Returns":net,
        "Gross Demand":quantity.where(demand,0), "Net Inventory Demand":(quantity-returns).clip(lower=0).where(demand,0),
        "Completed Quantity":quantity.where(completed,0), "Returned Quantity":returns.where(demand,0)})
    metrics = ["Gross Revenue", "Net Revenue After Returns", "Gross Demand", "Net Inventory Demand", "Completed Quantity", "Returned Quantity"]
    expected_sales = source.groupby(["Time","Category"])[metrics].sum()
    expected_sales["Order Count"] = source.groupby(["Time","Category"])["Order ID"].nunique()
    sales = read(sales_path)
    sales.Time = pd.to_datetime(sales.Time)
    sales = sales.set_index(["Time","Category"]).sort_index()
    assert sales.index.equals(expected_sales.sort_index().index)
    for metric in [*metrics, "Order Count"]:
        close(sales[metric], expected_sales[metric].reindex(sales.index))
    categories = read(categories_path).set_index("Category")
    full_categories = source.groupby("Category")["Net Revenue After Returns"].sum().sort_values(ascending=False)
    expected_categories = full_categories.iloc[:5].copy()
    expected_categories.loc["Other"] = full_categories.iloc[5:].sum()
    assert set(categories.index) == set(expected_categories.index)
    close(categories["Net Revenue After Returns"], expected_categories.reindex(categories.index))
    close(categories.Share, 100*expected_categories.reindex(categories.index)/net.sum())
    close(categories.Share.sum(),100)
    products = read(products_path).set_index("Product Key")
    prepared_products = analytics["product_performance"].set_index("Product Key")
    expected_top = prepared_products.nlargest(10,"Gross Revenue")
    assert set(products.index) == set(expected_top.index)
    # Every exported numeric field and timestamp must match the calculation table.
    checked = []
    for column in products:
        if column in prepared_products and pd.api.types.is_numeric_dtype(prepared_products[column]):
            close(products[column], prepared_products[column].reindex(products.index)); checked.append(column)
        elif column in ("First Transaction Time", "Last Transaction Time"):
            assert pd.to_datetime(products[column]).equals(pd.to_datetime(prepared_products[column].reindex(products.index)))
    # Independent revenue/demand aggregation for each exported product identity.
    source_products = source.groupby("Product Key")[metrics].sum()
    for metric in metrics:
        close(products[metric], source_products[metric].reindex(products.index))
    completed_orders = int(tx.loc[completed,"Order ID"].nunique())
    return {"status":"passed", "sales_export_rows":len(sales), "category_export_rows":len(categories),
        "product_export_rows":len(products), "checked_product_numeric_columns":checked,
        "gross_revenue":float(gross.sum()), "net_revenue":float(net.sum()),
        "distinct_orders_all_statuses":int(tx["Order ID"].nunique()), "completed_orders":completed_orders,
        "product_variations":int(tx.product_key.nunique()), "average_completed_order_value":float(gross.sum()/completed_orders),
        "category_shares_sum":float(categories.Share.sum()),
        "duplicate_product_names_in_top_ten":int(products.Product.duplicated().sum()),
        "missing_source_skus_in_top_ten":int(products.SKU.isna().sum())}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    for name in ("sales", "categories", "products"):
        parser.add_argument("--"+name, type=Path, required=True)
    args=parser.parse_args()
    print(json.dumps(audit(args.sales,args.categories,args.products), indent=2))
