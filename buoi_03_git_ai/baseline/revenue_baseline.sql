-- Baseline daily net revenue query; intentionally uses the raw order grain.
SELECT
    DATE(o.order_timestamp) AS order_date,
    p.category AS product_category,
    SUM(
        ROUND(
            CAST(o.quantity AS NUMERIC)
            * CAST(REPLACE(REPLACE(o.unit_price, ',', ''), ' VND', '') AS NUMERIC)
            * (1 - CAST(o.discount_pct AS NUMERIC))
        )
    ) AS net_revenue_vnd
FROM `raw.orders_raw` AS o
JOIN `raw.products` AS p
    ON o.product_id = p.product_id
WHERE UPPER(o.status) = 'PAID'
GROUP BY order_date, product_category
ORDER BY order_date, product_category;
