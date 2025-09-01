import argparse
import time
import json
import boto3
from datetime import datetime, timezone, timedelta

# Sample alerts definition
# criteria stored as JSON string so existing Lambda can json.loads it
SAMPLE_ALERTS = [
    {
        "alert_id": "alert-plate-12345678",
        "type": "plate",
        "criteria": {"plate": "123-45-678"},
        "ttl_days": 14,
        "target": "email"
    },
    {
        "alert_id": "alert-plate-test11111",
        "type": "plate",
        "criteria": {"plate": "TEST-11-111"},
        "ttl_days": 14,
        "target": "email"
    },
    {
        "alert_id": "alert-color-red",
        "type": "color",
        "criteria": {"color": "red"},
        "ttl_days": 30,
        "target": "email"
    },
    {
        "alert_id": "alert-geo-zone1",
        "type": "geo",
        "criteria": {"lat_min": 32.150, "lat_max": 32.180, "lon_min": 34.790, "lon_max": 34.820},
        "ttl_days": 7,
        "target": "email"
    },
    {
        "alert_id": "alert-color-blue-short",
        "type": "color",
        "criteria": {"color": "blue"},
        "ttl_days": 1,
        "target": "email"
    }
]

def main():
    parser = argparse.ArgumentParser(description="Seed sample alerts into VehicleAlerts table")
    parser.add_argument("--table", default="VehicleAlerts", help="Alert table name")
    parser.add_argument("--region", default=None, help="AWS region (optional; fall back to default profile region)")
    parser.add_argument("--dry-run", action="store_true", help="Print items only, do not write")
    args = parser.parse_args()

    session_kwargs = {}
    if args.region:
        session_kwargs["region_name"] = args.region
    dynamodb = boto3.resource("dynamodb", **session_kwargs)
    table = dynamodb.Table(args.table)

    now = datetime.now(timezone.utc)
    written = 0
    for alert in SAMPLE_ALERTS:
        expires_at = int((now + timedelta(days=alert["ttl_days"]) ).timestamp())
        item = {
            "alert_id": alert["alert_id"],
            "type": alert["type"],
            # store criteria as JSON string
            "criteria": json.dumps(alert["criteria"], separators=(",", ":")),
            "expires_at": expires_at,
            "target": alert["target"],
        }
        if args.dry_run:
            print("DRY-RUN ->", item)
        else:
            table.put_item(Item=item)
            written += 1
            print(f"Put {item['alert_id']}")

    if not args.dry_run:
        print(f"Seed complete: {written} alerts written to {args.table}")

if __name__ == "__main__":
    main()
