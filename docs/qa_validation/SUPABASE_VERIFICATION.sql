-- TESPH-DSS evaluation. Run one ID at a time in Supabase SQL Editor.
-- A01-A02 discover existing objects. A03 onward target ONLY the documented
-- private staging contract in DATASET_AND_QUERY_GUIDE.md. SELECT/CTE only.

-- A01 | Discover candidate application/staging relations
SELECT table_schema, table_name, table_type
FROM information_schema.tables
WHERE table_schema NOT IN ('pg_catalog', 'information_schema', 'auth', 'storage')
  AND table_name ~* '(sale|transaction|order|stock|refund|forecas|tesph)'
ORDER BY table_schema, table_name;

-- A02 | Inspect accessible candidate columns and keys
SELECT c.table_schema, c.table_name, c.ordinal_position, c.column_name,
       c.data_type, c.is_nullable,
       (SELECT string_agg(tc.constraint_type, ', ' ORDER BY tc.constraint_type)
        FROM information_schema.key_column_usage k
        JOIN information_schema.table_constraints tc
          ON (tc.constraint_catalog, tc.constraint_schema, tc.constraint_name, tc.table_schema, tc.table_name)
           = (k.constraint_catalog, k.constraint_schema, k.constraint_name, k.table_schema, k.table_name)
        WHERE (k.table_schema, k.table_name, k.column_name) = (c.table_schema, c.table_name, c.column_name)
       ) AS key_types
FROM information_schema.columns c
WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema', 'auth', 'storage')
  AND c.table_name ~* '(sale|transaction|order|stock|refund|forecas|tesph)'
ORDER BY c.table_schema, c.table_name, c.ordinal_position;

-- A03 | Reconcile each import and confirm the same run ID
WITH imported AS (
  SELECT 'tesph_qa_source' AS dataset, run_id, count(*) AS rows FROM tesph_qa_private.tesph_qa_source GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_actual', run_id, count(*) FROM tesph_qa_private.tesph_qa_actual GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_mapping', run_id, count(*) FROM tesph_qa_private.tesph_qa_mapping GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_stock', run_id, count(*) FROM tesph_qa_private.tesph_qa_stock GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_refunds', run_id, count(*) FROM tesph_qa_private.tesph_qa_refunds GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_forecast', run_id, count(*) FROM tesph_qa_private.tesph_qa_forecast GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_eligibility', run_id, count(*) FROM tesph_qa_private.tesph_qa_eligibility GROUP BY run_id
  UNION ALL SELECT 'tesph_qa_decisions', run_id, count(*) FROM tesph_qa_private.tesph_qa_decisions GROUP BY run_id
)
SELECT coalesce(m.dataset, i.dataset) AS dataset, coalesce(m.run_id, i.run_id) AS run_id,
       m.source_sha256, m.rule_version, m.file_sha256, m.expected_rows,
       coalesce(i.rows, 0) AS imported_rows,
       CASE WHEN m.dataset IS NOT NULL
              AND (i.dataset IS NOT NULL OR m.expected_rows = 0)
              AND m.expected_rows = coalesce(i.rows, 0)
            THEN 'PASS' ELSE 'FAIL' END AS result
FROM tesph_qa_private.tesph_qa_manifest m
FULL JOIN imported i USING (dataset, run_id)
ORDER BY dataset, run_id;

-- A04 | Critical fields, row keys, order grain, quantities and date coverage
SELECT 'prepared' AS relation, count(*) AS lines, count(DISTINCT line_id) AS unique_lines,
       count(DISTINCT order_token) AS orders,
       count(DISTINCT (order_token, product_token)) AS order_products,
       count(*) FILTER (WHERE run_id IS NULL OR line_id IS NULL OR order_token IS NULL OR product_token IS NULL) AS invalid_keys,
       count(*) FILTER (WHERE seller_sku_token IS NULL OR btrim(seller_sku_token) = '') AS missing_skus,
       count(*) FILTER (WHERE order_date IS NULL) AS missing_dates,
       count(*) FILTER (WHERE quantity IS NULL OR quantity <= 0 OR quantity::text IN ('NaN','Infinity','-Infinity')) AS invalid_quantities,
       min(order_date) AS first_date, max(order_date) AS last_date
FROM tesph_qa_private.tesph_qa_source
UNION ALL
SELECT 'actual', count(*), count(DISTINCT line_id), count(DISTINCT order_token),
       count(DISTINCT (order_token, product_token)),
       count(*) FILTER (WHERE run_id IS NULL OR line_id IS NULL OR order_token IS NULL OR product_token IS NULL),
       count(*) FILTER (WHERE seller_sku_token IS NULL OR btrim(seller_sku_token) = ''),
       count(*) FILTER (WHERE sales_date IS NULL),
       count(*) FILTER (WHERE sold_quantity IS NULL OR sold_quantity <= 0 OR sold_quantity::text IN ('NaN','Infinity','-Infinity')),
       min(sales_date), max(sales_date)
FROM tesph_qa_private.tesph_qa_actual;

-- B01 | All source statuses, including Completed, Delivered and Order Received
SELECT coalesce(order_status, '[missing]') AS order_status, reported_decision,
       count(*) AS prepared_lines, count(DISTINCT order_token) AS orders,
       sum(quantity) AS recorded_units
FROM tesph_qa_private.tesph_qa_source
GROUP BY 1, 2
ORDER BY prepared_lines DESC, order_status;

-- B02 | Recalculate every inclusion/exclusion independently of the ETL flag
WITH normalized AS (
  SELECT *, lower(regexp_replace(order_status, '^[[:space:]]+|[[:space:]]+$', '', 'g')) AS status
  FROM tesph_qa_private.tesph_qa_source
), classified AS (
  SELECT *, CASE
    WHEN status IN ('delivered','cancelled','shipping','to ship') THEN 'Excluded: non-sale status'
    WHEN status LIKE 'order received, but buyer can raise return/refund until%' THEN 'Excluded: open return/refund deadline'
    WHEN status IN ('completed','order received') THEN
      CASE WHEN order_date IS NOT NULL AND quantity > 0
                 AND quantity::text NOT IN ('NaN','Infinity','-Infinity')
           THEN 'Included' ELSE 'Excluded: invalid date or quantity' END
    ELSE 'Unresolved: unrecognized or missing status'
  END AS expected_decision
  FROM normalized
)
SELECT expected_decision, reported_decision, count(*) AS lines, sum(quantity) AS recorded_units,
       count(*) FILTER (WHERE expected_decision IS DISTINCT FROM reported_decision) AS mismatches
FROM classified
GROUP BY 1, 2
ORDER BY 1, 2;

-- C01 | Source line vs SQLite export. Returns only discrepancies.
WITH expected AS (
  SELECT * FROM tesph_qa_private.tesph_qa_source
  WHERE lower(regexp_replace(order_status, '^[[:space:]]+|[[:space:]]+$', '', 'g'))
        IN ('completed','order received')
    AND order_date IS NOT NULL AND quantity > 0
    AND quantity::text NOT IN ('NaN','Infinity','-Infinity')
)
SELECT coalesce(e.run_id, a.run_id) AS run_id, coalesce(e.line_id, a.line_id) AS line_id,
       CASE WHEN e.line_id IS NULL THEN 'incorrectly included'
            WHEN a.line_id IS NULL THEN 'missing actual sale'
            ELSE 'different quantity, date, status or identity' END AS issue
FROM expected e FULL JOIN tesph_qa_private.tesph_qa_actual a USING (run_id, line_id)
WHERE e.line_id IS NULL OR a.line_id IS NULL
   OR (e.order_token, e.product_token, e.seller_sku_token, e.order_status, e.order_date, e.quantity)
      IS DISTINCT FROM (a.order_token, a.product_token, a.seller_sku_token, a.order_status, a.sales_date, a.sold_quantity)
ORDER BY line_id;

-- C02 | Duplicate run/line IDs. Multiple product lines per order are legitimate.
SELECT relation, run_id, line_id, count(*) AS occurrences
FROM (
  SELECT 'prepared' AS relation, run_id, line_id FROM tesph_qa_private.tesph_qa_source
  UNION ALL SELECT 'actual', run_id, line_id FROM tesph_qa_private.tesph_qa_actual
) lines
GROUP BY 1, 2, 3 HAVING count(*) > 1;

-- C03 | Inspect apparent repeated order/product/date grain and status overlap
WITH groups AS (
  SELECT order_token, product_token, order_date, count(*) AS lines,
         count(DISTINCT order_status) AS statuses
  FROM tesph_qa_private.tesph_qa_source
  GROUP BY 1, 2, 3
), orders AS (
  SELECT order_token, count(DISTINCT order_status) AS statuses
  FROM tesph_qa_private.tesph_qa_source GROUP BY 1
)
SELECT count(*) FILTER (WHERE lines > 1) AS repeated_order_product_date_groups,
       count(*) FILTER (WHERE statuses > 1) AS mixed_status_groups,
       (SELECT count(*) FROM orders WHERE statuses > 1) AS mixed_status_orders
FROM groups;

-- C04 | Financial volume is intentionally limited to recorded units
SELECT order_status, count(*) AS actual_lines, count(DISTINCT order_token) AS distinct_orders,
       sum(sold_quantity) AS sold_units
FROM tesph_qa_private.tesph_qa_actual
GROUP BY GROUPING SETS ((order_status), ())
ORDER BY order_status NULLS LAST;

-- D01 | Product population and seller SKU coverage
WITH sold AS (
  SELECT run_id, product_token, sum(sold_quantity) AS units
  FROM tesph_qa_private.tesph_qa_actual GROUP BY 1, 2
)
SELECT count(DISTINCT s.product_token) AS source_products,
       count(DISTINCT s.seller_sku_token) AS distinct_source_skus,
       count(DISTINCT a.product_token) AS products_with_sales,
       count(DISTINCT s.product_token) FILTER (WHERE a.product_token IS NULL) AS products_without_sales
FROM tesph_qa_private.tesph_qa_source s LEFT JOIN sold a USING (run_id, product_token);

-- D02 | Seller SKU totals including a separate blank-source group
SELECT seller_sku_token, count(*) AS actual_lines, count(DISTINCT product_token) AS products,
       count(DISTINCT order_token) AS orders, sum(sold_quantity) AS sold_units
FROM tesph_qa_private.tesph_qa_actual
GROUP BY 1 ORDER BY sold_units DESC;

-- D03 | Conflicting or missing accepted analysis keys. Returns exceptions.
SELECT 'duplicate product' AS issue, product_token AS token, count(*) AS entries
FROM tesph_qa_private.tesph_qa_mapping GROUP BY product_token HAVING count(*) > 1
UNION ALL
SELECT 'duplicate analysis SKU', analysis_sku_token, count(*)
FROM tesph_qa_private.tesph_qa_mapping GROUP BY analysis_sku_token HAVING count(*) > 1
UNION ALL
SELECT 'invalid identity provenance', product_token, 1
FROM tesph_qa_private.tesph_qa_mapping
WHERE product_token IS NULL OR analysis_sku_token IS NULL
   OR (identity_basis = 'Seller SKU' AND seller_sku_token IS DISTINCT FROM analysis_sku_token)
   OR (identity_basis = 'Internal product identity' AND seller_sku_token IS NOT NULL)
   OR identity_basis IS NULL OR identity_basis NOT IN ('Seller SKU','Internal product identity');

-- D04 | Source SKU conflicts to review. A reused SKU is not a unique product key.
SELECT seller_sku_token, count(DISTINCT product_token) AS products
FROM tesph_qa_private.tesph_qa_source WHERE seller_sku_token IS NOT NULL
GROUP BY seller_sku_token HAVING count(DISTINCT product_token) > 1
ORDER BY products DESC;

-- E01 | Refund evidence by status/decision, and exact order/product join coverage
WITH ids AS (
  SELECT DISTINCT run_id, order_token, product_token FROM tesph_qa_private.tesph_qa_source
)
SELECT f.refund_status, f.review_decision, f.review_reason, count(*) AS lines,
       sum(f.recorded_units) AS recorded_units,
       count(*) FILTER (WHERE s.order_token IS NULL) AS unmatched_order_products
FROM tesph_qa_private.tesph_qa_refunds f LEFT JOIN ids s USING (run_id, order_token, product_token)
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;

-- E02 | Stock coverage and actual sales after the dated snapshot
WITH snapshot AS (
  SELECT run_id, min(snapshot_date) AS first_snapshot, max(snapshot_date) AS last_snapshot,
         count(*) AS stock_rows, count(*) FILTER (WHERE stock_units = 0) AS zero_stock_rows
  FROM tesph_qa_private.tesph_qa_stock GROUP BY run_id
)
SELECT s.*, count(a.line_id) AS post_snapshot_sales_lines, coalesce(sum(a.sold_quantity), 0) AS post_snapshot_units
FROM snapshot s LEFT JOIN tesph_qa_private.tesph_qa_actual a
  ON a.run_id = s.run_id AND a.sales_date > s.last_snapshot
GROUP BY s.run_id, s.first_snapshot, s.last_snapshot, s.stock_rows, s.zero_stock_rows;

-- E03 | Forecast eligibility, output coverage, no implicit zero for missing outputs
WITH f AS (
  SELECT run_id, analysis_sku_token, count(*) AS days,
         count(DISTINCT forecast_date) AS distinct_days, sum(forecast_units) AS units
  FROM tesph_qa_private.tesph_qa_forecast GROUP BY 1, 2
)
SELECT 'forecast' AS scope, 'outputs' AS reason, count(*) AS products,
       count(*) FILTER (WHERE days <> 7 OR distinct_days <> 7) AS invalid_day_counts,
       count(*) FILTER (WHERE units > 0) AS positive_forecasts
FROM f
UNION ALL
SELECT 'eligibility', eligibility_reason, count(*), NULL, NULL
FROM tesph_qa_private.tesph_qa_eligibility GROUP BY 2;

-- E04 | Verify already-produced forecast, risk and restock arithmetic. Exceptions only.
WITH f AS (
  SELECT run_id, analysis_sku_token, sum(forecast_units) AS units
  FROM tesph_qa_private.tesph_qa_forecast GROUP BY 1, 2
), expected AS (
  SELECT run_id, analysis_sku_token, units, stock_units, d.forecast_units AS risk_units,
         target_units, restock_units,
         ceil(units / 7 * (lead_days + 7)) + ceil(units / 7) AS expected_target
  FROM f FULL JOIN tesph_qa_private.tesph_qa_decisions d USING (run_id, analysis_sku_token)
)
SELECT run_id, analysis_sku_token, units, risk_units, target_units, expected_target, restock_units
FROM expected
WHERE units IS NULL OR risk_units IS NULL OR abs(units - risk_units) > 0.00000001
   OR target_units IS DISTINCT FROM expected_target
   OR restock_units IS DISTINCT FROM greatest(0, ceil(expected_target - stock_units));

-- E05 | Reconcile sales-derived inputs vs actual volume by product and month
WITH h AS (
  SELECT run_id, product_token, date_trunc('month', order_date)::date AS month,
         sum(historical_demand_units) AS historical_gross, sum(order_returned_units) AS order_returned
  FROM tesph_qa_private.tesph_qa_source GROUP BY 1, 2, 3
), a AS (
  SELECT run_id, product_token, date_trunc('month', sales_date)::date AS month,
         sum(sold_quantity) AS actual_gross
  FROM tesph_qa_private.tesph_qa_actual GROUP BY 1, 2, 3
)
SELECT month, sum(historical_gross) AS historical_gross, sum(coalesce(actual_gross,0)) AS actual_gross,
       sum(order_returned) AS order_returned,
       count(*) FILTER (WHERE historical_gross IS DISTINCT FROM coalesce(actual_gross,0)) AS differing_product_months
FROM h FULL JOIN a USING (run_id, product_token, month)
GROUP BY month ORDER BY month;

-- E06 | Verify application decisions are linked to accepted, eligible keys
WITH output AS (
  SELECT DISTINCT run_id, analysis_sku_token FROM tesph_qa_private.tesph_qa_forecast
), eligible AS (
  SELECT run_id, product_token, analysis_sku_token FROM tesph_qa_private.tesph_qa_eligibility WHERE eligible
)
SELECT count(*) FILTER (WHERE e.analysis_sku_token IS NULL) AS forecast_without_eligibility,
       count(*) FILTER (WHERE o.analysis_sku_token IS NULL) AS eligible_without_forecast,
       count(*) FILTER (WHERE m.analysis_sku_token IS NULL) AS keys_without_accepted_mapping
FROM output o FULL JOIN eligible e USING (run_id, analysis_sku_token)
LEFT JOIN tesph_qa_private.tesph_qa_mapping m USING (run_id, analysis_sku_token);

-- E07 | Count ranked vs unranked and prescribed units
SELECT count(*) AS decision_rows, count(mca_rank) AS ranked, count(DISTINCT mca_rank) AS distinct_ranks,
       count(*) FILTER (WHERE (mca_rank IS NULL) <> (mca_score IS NULL)) AS inconsistent_mca_fields,
       count(*) FILTER (WHERE restock_units > 0) AS positive_restock_products,
       sum(restock_units) AS prescribed_units
FROM tesph_qa_private.tesph_qa_decisions;
