import pandas as pd

from sales_processing import build_processed_sales_table, sales_line_facts


def test_processed_sales_keeps_only_recorded_completed_positive_quantity_lines():
    source = pd.DataFrame(
        {
            "Order Status": ["Completed", "completed", "Cancelled", "Order Received", "Completed", "Completed", "Completed"],
            "Quantity": [2, 0, 4, 3, -1, 1, float("inf")],
            "Order Creation Date": ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05", "bad-date", "2026-01-06"],
            "SKU Reference No.": ["001", "002", "003", "004", None, "006", "007"],
        }
    )

    sales = build_processed_sales_table(source)

    assert len(sales) == 2
    assert sales.loc[0, "SKU Reference No."] == "001"
    assert sales.loc[0, "Actual Sales Quantity"] == 2
    assert sales.loc[0, "Sales Status"] == "Completed"
    assert len(source) == 7  # The source frame is not changed.


def test_processed_sales_preserves_missing_sku_instead_of_guessing():
    source = pd.DataFrame(
        {
            "Order Status": ["Completed"],
            "Quantity": [1],
            "Order Creation Date": ["2026-01-01"],
            "SKU Reference No.": [pd.NA],
        }
    )

    sales = build_processed_sales_table(source)

    assert pd.isna(sales.loc[0, "SKU Reference No."])

def test_received_statuses_and_cancelled_lines():
    source = pd.DataFrame({
        "Order Status": ["Completed", "Delivered", "Order Received",
                         "Order Received, but buyer can raise return/refund until 2026-04-30",
                         "Cancelled", "Shipping", "To ship"],
        "Quantity": [2, 3, 4, 5, 6, 7, 8],
        "order_date": ["2026-04-24"] * 7,
    })
    before = source.copy(deep=True)
    result = build_processed_sales_table(source)
    assert result["Actual Sales Quantity"].tolist() == [2, 4]
    assert result["Sales Status"].tolist() == ["Completed", "Order Received"]
    pd.testing.assert_frame_equal(source, before)


def test_sales_reconciliation_counts_every_line_once():
    source = pd.DataFrame({
        "Order Status": ["Completed", "Delivered", "Completed", "Cancelled", None,
                         "Order Received, but buyer can raise return/refund until 2026-04-30"],
        "Quantity": pd.Series(["2", "1", None, "9", "8", "4"], dtype="string"),
        "order_date": ["2026-04-24", "invalid", *["2026-04-24"] * 4],
    })
    facts = sales_line_facts(source)
    assert facts["Sales Decision"].value_counts().to_dict() == {
        "Included": 1,
        "Excluded: invalid date or quantity": 1,
        "Excluded: non-sale status": 2,
        "Excluded: open return/refund deadline": 1,
        "Unresolved: unrecognized or missing status": 1,
    }
    assert facts["Actual Sales Quantity"].sum() == 2


def test_internal_product_identity_requires_unique_valid_stock_match():
    from active_inventory import resolve_product_identities
    source = pd.DataFrame({
        "SKU": [None, None, None, None, None, "real"],
        "product_key": ["a", "b", "b", "c", "d", "e"],
        "match_status": ["candidate"] * 6,
        "mapping_review_required": [False, False, False, True, False, False],
        "stock_valid": [True, True, True, True, False, True],
    })
    before = source.copy(deep=True)
    result = resolve_product_identities(source)
    assert result.loc[0, "SKU"] == "INTERNAL::a"
    assert result.loc[1:4, "SKU"].isna().all()
    assert result.loc[5, "SKU"] == "real"
    assert pd.isna(result.loc[0, "Seller SKU"])
    pd.testing.assert_frame_equal(resolve_product_identities(result), result)
    pd.testing.assert_frame_equal(source, before)
