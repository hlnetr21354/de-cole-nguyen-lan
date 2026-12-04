---
name: python-etl
description: Build reliable Python ETL pipelines for CSV, JSONL, and text data, including validation, deduplication, payment reconciliation, and reporting. Use when reading or cleaning source files, joining datasets, handling malformed records, or producing business metrics.
---

# Python ETL

## Workflow

- Inspect source headers, representative values, row counts, and business rules before coding.
- Resolve input and output paths relative to the project or command-line arguments; never hardcode machine-specific paths.
- Use dictionaries for keyed joins and last-write-wins deduplication, and sets for membership checks.
- Parse money with `Decimal` or integer minor units. Normalize currency formatting before parsing.
- Keep the latest valid order version by parsed timestamp, with a deterministic tie-breaker.
- Validate every record and quarantine rejected rows with specific reasons; do not silently discard them.
- Stream JSONL one line at a time, isolating malformed lines without stopping the pipeline.
- Normalize timestamps to an explicit timezone and use structured `logging` levels instead of `print()` for operational messages.
- Make outputs reproducible and measure runtime with `time.perf_counter()` on representative input.

## Payment reconciliation

- Reconcile only the final, validated paid orders against successful payment events.
- Report missing payments, duplicate successful charges, and differences between expected and actual paid totals as distinct anomaly types.
- Keep event-level details and normalized timestamps in the output for auditability.

## Validation

- Test malformed CSV/JSONL values, duplicate order versions, invalid quantities and discounts, missing or restricted customers, and timestamp boundaries.
- Compare output counts and totals to independently established ground truth; distinguish observed results from expected values.
