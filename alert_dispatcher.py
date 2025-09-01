import os
import json
import boto3
from datetime import datetime, timezone
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource("dynamodb")
alerts_table = dynamodb.Table("VehicleAlerts")
sns = boto3.client("sns")

TOPIC_ARN = os.environ["ALERTS_TOPIC_ARN"]

def lambda_handler(event, context):
    # Records come from DynamoDB Streams on VehicleMetadata
    # NEW_IMAGE contains the latest state of a plate: plate, timestamp, color, location, etc.
    # We’ll evaluate all active alerts against each updated vehicle.
    now = int(datetime.now(timezone.utc).timestamp())

    # Preload active alerts once per batch (perf)
    active_alerts = []
    scan_kwargs = {
        "FilterExpression": Attr("expires_at").gt(now)
    }
    resp = alerts_table.scan(**scan_kwargs)
    active_alerts.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        scan_kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        resp = alerts_table.scan(**scan_kwargs)
        active_alerts.extend(resp.get("Items", []))

    for record in event.get("Records", []):
        if record.get("eventName") not in ("INSERT", "MODIFY"):
            continue

        new_image = record["dynamodb"].get("NewImage", {})
        vehicle = dynamodb_json_to_plain(new_image)

        # Expected fields in VehicleMetadata item
        vehicle_plate = vehicle.get("plate")
        vehicle_color = vehicle.get("color")
        vehicle_location = vehicle.get("location")
        vehicle_ts = vehicle.get("timestamp")

        for alert in active_alerts:
            alert_type = alert.get("type")
            criteria = alert.get("criteria")
            try:
                # criteria may be stored as a string (S) originally - keep robust:
                if isinstance(criteria, str):
                    crit = json.loads(criteria)
                else:
                    crit = criteria
            except Exception:
                crit = {}

            matched = False

            if alert_type == "plate" and vehicle_plate and crit.get("plate") == vehicle_plate:
                matched = True

            elif alert_type == "color" and vehicle_color and crit.get("color") == vehicle_color:
                matched = True

            elif alert_type == "geo":
                # Example: crit = {"lat_min":..., "lat_max":..., "lon_min":..., "lon_max":...}
                loc = vehicle_location or {}
                lat = loc.get("lat")
                lon = loc.get("lon")
                if lat is not None and lon is not None:
                    if (crit.get("lat_min") <= lat <= crit.get("lat_max") and
                        crit.get("lon_min") <= lon <= crit.get("lon_max")):
                        matched = True

            if matched:
                publish_alert(alert, vehicle)

    return {"status": "ok"}

def publish_alert(alert, vehicle):
    message = {
        "alert_id": alert.get("alert_id"),
        "type": alert.get("type"),
        "criteria": alert.get("criteria"),
        "vehicle": vehicle,
        "triggered_at": datetime.now(timezone.utc).isoformat()
    }
    sns.publish(
        TopicArn=TOPIC_ARN,
        Subject=f"Vehicle Alert - {alert.get('type','unknown')}",
        Message=json.dumps(message, ensure_ascii=False, indent=2)
    )

def dynamodb_json_to_plain(new_image):
    """
    Convert DynamoDB Streams JSON to plain Python dict.
    Handles simple DynamoDB types S, N, M, L, BOOL, NULL.
    """
    def convert_attr(attr):
        if "S" in attr: return attr["S"]
        if "N" in attr:
            n = attr["N"]
            # try int then float
            try:
                if "." in n: return float(n)
                return int(n)
            except: return float(n)
        if "BOOL" in attr: return attr["BOOL"]
        if "NULL" in attr: return None
        if "M" in attr: return {k: convert_attr(v) for k, v in attr["M"].items()}
        if "L" in attr: return [convert_attr(v) for v in attr["L"]]
        # Fallback: return raw
        return attr

    return {k: convert_attr(v) for k, v in new_image.items()}
