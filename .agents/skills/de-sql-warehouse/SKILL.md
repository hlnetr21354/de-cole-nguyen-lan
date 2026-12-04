---
name: de-sql-warehouse
description: Design maintainable SQL and dbt warehouse models for trustworthy analytics, including staging and fact layers, deduplication, data tests, and partition-aware incremental processing. Use when building revenue aggregates, dbt models, or warehouse transformations.
---

# SQL Data Warehouse and dbt

## Workflow

- Confirm source columns, row grain, SQL engine, and the business definition of each metric.
- Separate source cleanup from facts and aggregates with explicit staging CTEs and explicit column lists; never use `SELECT *`.
- Deduplicate by the business key with `ROW_NUMBER()` ordered by the latest source timestamp and a deterministic tie-breaker.
- Normalize category labels consistently and cast values safely before aggregation.
- Use `source()` and `ref()` in dbt models rather than hardcoded warehouse object names.
- For large facts, partition by the reporting date and choose an incremental strategy that safely replaces or merges affected partitions.
- Include a direct filter on the partition column for incremental runs; state the lookback assumption for late-arriving data.
- Add `not_null`, uniqueness/grain, and business-domain checks as schema tests or singular SQL tests.
- Validate the result against source counts and known business totals; do not claim pruning or runtime improvements without query-plan or warehouse evidence.
