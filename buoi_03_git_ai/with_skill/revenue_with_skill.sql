{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={
        'field': 'order_date',
        'data_type': 'date',
        'granularity': 'day'
    }
) }}

WITH stg_orders AS (
    SELECT
        CAST(order_id AS STRING) AS order_id,
        CAST(product_id AS STRING) AS product_id,
        SAFE_CAST(quantity AS INT64) AS quantity,
        SAFE_CAST(
            REGEXP_REPLACE(CAST(unit_price AS STRING), r'[^0-9.-]', '')
            AS NUMERIC
        ) AS unit_price_vnd,
        SAFE_CAST(discount_pct AS NUMERIC) AS discount_pct,
        SAFE_CAST(order_timestamp AS TIMESTAMP) AS order_timestamp,
        UPPER(TRIM(CAST(status AS STRING))) AS order_status
    FROM {{ source('raw', 'orders_raw') }}
    {% if is_incremental() %}
    WHERE SAFE_CAST(order_timestamp AS TIMESTAMP)
        >= TIMESTAMP(DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY))
    {% endif %}
),
stg_products AS (
    SELECT
        CAST(product_id AS STRING) AS product_id,
        TRIM(LOWER(CAST(category AS STRING))) AS product_category
    FROM {{ source('raw', 'products') }}
),
deduplicated_orders AS (
    SELECT
        order_id,
        product_id,
        quantity,
        unit_price_vnd,
        discount_pct,
        order_timestamp,
        order_status
    FROM stg_orders
    WHERE order_id IS NOT NULL
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY order_id
        ORDER BY
            order_timestamp DESC,
            TO_JSON_STRING(STRUCT(
                product_id,
                quantity,
                unit_price_vnd,
                discount_pct,
                order_status
            )) DESC
    ) = 1
),
fct_daily_revenue AS (
    SELECT
        DATE(o.order_timestamp, 'Asia/Ho_Chi_Minh') AS order_date,
        p.product_category,
        SUM(
            CAST(
                ROUND(
                    o.quantity * o.unit_price_vnd * (1 - o.discount_pct)
                ) AS INT64
            )
        ) AS net_revenue_vnd
    FROM deduplicated_orders AS o
    INNER JOIN stg_products AS p
        ON o.product_id = p.product_id
    WHERE o.order_status = 'PAID'
        AND o.order_timestamp IS NOT NULL
        AND DATE(o.order_timestamp) <= DATE '2026-12-31'
        AND o.quantity > 0
        AND o.unit_price_vnd >= 0
        AND o.discount_pct BETWEEN 0 AND 1
    GROUP BY order_date, product_category
)
SELECT
    order_date,
    product_category,
    net_revenue_vnd
FROM fct_daily_revenue
