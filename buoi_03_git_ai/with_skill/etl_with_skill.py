import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


VIETNAM_TZ = timezone(timedelta(hours=7))
MAX_ORDER_DATE = date(2026, 12, 31)
ANOMALY_FIELDS = [
    "anomaly_type",
    "order_id",
    "customer_id",
    "customer_name",
    "city",
    "product_id",
    "product_name",
    "expected_net_amount",
    "actual_paid_amount",
    "success_event_count",
    "event_ids",
    "paid_at_vietnam",
    "details",
]


def read_csv_rows(path):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def parse_timestamp(value):
    timestamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=VIETNAM_TZ)
    return timestamp.astimezone(VIETNAM_TZ)


def parse_order_timestamp(value):
    try:
        return parse_timestamp(value)
    except (AttributeError, ValueError):
        return None


def normalize_label(value):
    return " ".join((value or "").split()).title()


def deduplicate_orders(path):
    latest_by_id = {}
    missing_id_rows = []
    row_count = 0

    with path.open("r", encoding="utf-8-sig", newline="") as source:
        for row_count, row in enumerate(csv.DictReader(source), start=1):
            order_id = (row.get("order_id") or "").strip()
            if not order_id:
                missing_id_rows.append(row)
                continue

            timestamp = parse_order_timestamp(row.get("order_timestamp", ""))
            sort_timestamp = timestamp or datetime.min.replace(tzinfo=timezone.utc)
            previous = latest_by_id.get(order_id)
            if previous is None or (sort_timestamp, row_count) >= previous[:2]:
                latest_by_id[order_id] = (sort_timestamp, row_count, row)

    orders = [entry[2] for entry in latest_by_id.values()]
    orders.extend(missing_id_rows)
    return orders, row_count, row_count - len(orders)


def validate_order(row, customers, blacklist, products):
    reasons = []
    customer_id = (row.get("customer_id") or "").strip()
    product_id = (row.get("product_id") or "").strip()

    if not customer_id:
        reasons.append("missing customer_id")
    elif customer_id not in customers:
        reasons.append("customer_id not found")
    if customer_id in blacklist:
        reasons.append("customer is blacklisted")
    if not product_id or product_id not in products:
        reasons.append("product_id not found")

    try:
        quantity = int((row.get("quantity") or "").strip())
        if quantity <= 0:
            reasons.append("quantity must be a positive integer")
    except (TypeError, ValueError):
        quantity = 0
        reasons.append("quantity must be a positive integer")

    try:
        cleaned_price = (row.get("unit_price") or "").replace(",", "").replace(" ", "")
        unit_price = Decimal(cleaned_price)
        if not unit_price.is_finite() or unit_price < 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        unit_price = Decimal(0)
        reasons.append("unit_price must be a non-negative number")

    try:
        discount = Decimal((row.get("discount_pct") or "").strip())
        if not discount.is_finite() or not Decimal(0) <= discount <= Decimal(1):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        discount = Decimal(0)
        reasons.append("discount_pct must be between 0 and 1")

    order_timestamp = parse_order_timestamp(row.get("order_timestamp", ""))
    if order_timestamp is None:
        reasons.append("order_timestamp is invalid")
    elif order_timestamp.date() > MAX_ORDER_DATE:
        reasons.append("order_timestamp is after 2026-12-31")

    return reasons, quantity, unit_price, discount


def read_payment_events(path):
    successful_by_order = defaultdict(list)
    event_errors = []

    with path.open("r", encoding="utf-8-sig") as source:
        for line_number, line in enumerate(source, start=1):
            raw_line = line.rstrip("\r\n")
            try:
                event = json.loads(raw_line)
                order_id = str(event["order_id"]).strip()
                payment_status = str(event["payment_status"]).strip().upper()
                paid_amount = Decimal(str(event["paid_amount"]))
                paid_at = parse_timestamp(event["paid_at"])
                if not order_id:
                    raise ValueError("order_id must not be empty")
                if not paid_amount.is_finite() or paid_amount < 0:
                    raise ValueError("paid_amount must be a non-negative number")
                if payment_status == "SUCCESS":
                    successful_by_order[order_id].append(
                        {
                            "event_id": str(event.get("event_id", "")),
                            "paid_amount": paid_amount,
                            "paid_at": paid_at.isoformat(timespec="seconds"),
                        }
                    )
            except (
                json.JSONDecodeError,
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                InvalidOperation,
            ) as error:
                event_errors.append(
                    {"line_number": line_number, "error": str(error), "raw_line": raw_line}
                )

    return successful_by_order, event_errors


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_pipeline(data_dir, output_dir):
    customers = {}
    for row in read_csv_rows(data_dir / "customers.csv"):
        customer_id = (row.get("customer_id") or "").strip()
        if customer_id:
            row["full_name"] = normalize_label(row.get("full_name", ""))
            row["city"] = normalize_label(row.get("city", ""))
            customers[customer_id] = row

    products = {}
    for row in read_csv_rows(data_dir / "products.csv"):
        product_id = (row.get("product_id") or "").strip()
        if product_id:
            row["category"] = normalize_label(row.get("category", ""))
            products[product_id] = row

    with (data_dir / "blacklist_customers.txt").open(
        "r", encoding="utf-8-sig"
    ) as source:
        blacklist = {line.strip() for line in source if line.strip()}

    orders, input_order_count, duplicate_count = deduplicate_orders(
        data_dir / "orders_raw.csv"
    )
    successful_by_order, event_errors = read_payment_events(
        data_dir / "payment_events.jsonl"
    )
    quarantined = []
    anomalies = []
    paid_order_count = 0
    net_revenue = 0
    revenue_by_channel = defaultdict(int)
    revenue_by_category = defaultdict(int)
    revenue_by_city = defaultdict(int)
    anomaly_counts = Counter()

    for row in orders:
        reasons, quantity, unit_price, discount = validate_order(
            row, customers, blacklist, products
        )
        if reasons:
            quarantined.append({**row, "quarantine_reasons": "; ".join(reasons)})
            continue

        if (row.get("status") or "").strip().upper() != "PAID":
            continue

        net_amount = int(
            (quantity * unit_price * (Decimal(1) - discount)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        paid_order_count += 1
        net_revenue += net_amount
        channel = (row.get("channel") or "UNKNOWN").strip() or "UNKNOWN"
        product = products[row["product_id"].strip()]
        category = (product.get("category") or "UNKNOWN").strip() or "UNKNOWN"
        customer = customers[row["customer_id"].strip()]
        city = customer.get("city", "UNKNOWN") or "UNKNOWN"
        revenue_by_channel[channel] += net_amount
        revenue_by_category[category] += net_amount
        revenue_by_city[city] += net_amount

        order_id = row["order_id"].strip()
        events = successful_by_order.get(order_id, [])
        actual_amount = sum((event["paid_amount"] for event in events), Decimal(0))
        common = {
            "order_id": order_id,
            "customer_id": row["customer_id"].strip(),
            "customer_name": customer.get("full_name", ""),
            "city": city,
            "product_id": row["product_id"].strip(),
            "product_name": product.get("product_name", ""),
            "expected_net_amount": net_amount,
            "actual_paid_amount": str(actual_amount),
            "success_event_count": len(events),
            "event_ids": ";".join(event["event_id"] for event in events),
            "paid_at_vietnam": ";".join(event["paid_at"] for event in events),
        }

        if not events:
            anomalies.append(
                {
                    **common,
                    "anomaly_type": "MISSING_PAYMENT",
                    "details": "PAID order has no SUCCESS payment event",
                }
            )
            anomaly_counts["MISSING_PAYMENT"] += 1
        if len(events) >= 2:
            anomalies.append(
                {
                    **common,
                    "anomaly_type": "DOUBLE_CHARGE",
                    "details": f"Found {len(events)} SUCCESS payment events",
                }
            )
            anomaly_counts["DOUBLE_CHARGE"] += 1
        if events and actual_amount != Decimal(net_amount):
            anomalies.append(
                {
                    **common,
                    "anomaly_type": "AMOUNT_MISMATCH",
                    "details": f"Difference: {actual_amount - Decimal(net_amount)} VND",
                }
            )
            anomaly_counts["AMOUNT_MISMATCH"] += 1

    output_dir.mkdir(parents=True, exist_ok=True)
    quarantine_fields = list(orders[0].keys()) + ["quarantine_reasons"] if orders else [
        "order_id",
        "quarantine_reasons",
    ]
    write_csv(output_dir / "order_anomalies.csv", ANOMALY_FIELDS, anomalies)
    write_csv(output_dir / "quarantined_orders.csv", quarantine_fields, quarantined)
    write_csv(
        output_dir / "payment_event_errors.csv",
        ["line_number", "error", "raw_line"],
        event_errors,
    )

    summary = {
        "input_order_rows": input_order_count,
        "duplicate_order_rows_removed": duplicate_count,
        "deduplicated_order_count": len(orders),
        "quarantined_order_count": len(quarantined),
        "valid_paid_order_count": paid_order_count,
        "net_revenue_vnd": net_revenue,
        "anomaly_counts": dict(anomaly_counts),
        "invalid_payment_event_count": len(event_errors),
        "net_revenue_by_channel_vnd": dict(sorted(revenue_by_channel.items())),
        "net_revenue_by_category_vnd": dict(sorted(revenue_by_category.items())),
        "net_revenue_by_city_vnd": dict(sorted(revenue_by_city.items())),
    }
    with (output_dir / "net_revenue_summary.json").open(
        "w", encoding="utf-8"
    ) as target:
        json.dump(summary, target, ensure_ascii=False, indent=2)

    return summary


def main():
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Validate orders, calculate net revenue, and reconcile payment events."
    )
    parser.add_argument("--data-dir", type=Path, default=script_dir.parent / "raw_data")
    parser.add_argument("--output-dir", type=Path, default=script_dir / "reports")
    args = parser.parse_args()

    summary = run_pipeline(args.data_dir, args.output_dir)
    print(f"Net revenue: {summary['net_revenue_vnd']:,} VND")
    print(f"Valid PAID orders: {summary['valid_paid_order_count']:,}")
    print(f"Quarantined orders: {summary['quarantined_order_count']:,}")
    print(f"Anomaly report: {args.output_dir / 'order_anomalies.csv'}")


if __name__ == "__main__":
    main()
