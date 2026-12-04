-- dbt singular test: return rows when the daily category grain is invalid.
SELECT
    order_date,
    product_category,
    net_revenue_vnd,
    'null required value or negative revenue' AS test_failure
FROM {{ ref('revenue_with_skill') }}
WHERE order_date IS NULL
    OR product_category IS NULL
    OR net_revenue_vnd IS NULL
    OR net_revenue_vnd < 0

UNION ALL

SELECT
    order_date,
    product_category,
    SUM(net_revenue_vnd) AS net_revenue_vnd,
    'duplicate daily category grain' AS test_failure
FROM {{ ref('revenue_with_skill') }}
GROUP BY order_date, product_category
HAVING COUNT(*) > 1
