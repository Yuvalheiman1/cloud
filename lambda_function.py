import os
import boto3
import json
import traceback
from decimal import Decimal
from datetime import datetime, timezone

# Helper: safe JSON dump that can handle Decimal (for logging only)
def to_json(obj):
    def _default(o):
        if isinstance(o, Decimal):
            # Convert to float for readability; could use str(o) if exact precision needed
            return float(o)
        return str(o)
    try:
        return json.dumps(obj, indent=2, default=_default)
    except Exception as e:
        return f"<unserializable: {e}>"

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')

# Environment-configurable resources (fallback to original names for backward compatibility)
VEHICLE_TABLE_NAME = os.environ.get('VEHICLE_TABLE_NAME', 'VehicleMetadata')

def log_json(level: str, message: str, **fields):
    base = {
        "level": level,
        "msg": message,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    if fields:
        base.update(fields)
    print(json.dumps(base, ensure_ascii=False))

def lambda_handler(event, context):
    try:
        log_json("info", "received_event", event=event)

        # Extract bucket and key from EventBridge event
        detail = event.get('detail', {})
        bucket = detail.get('bucket', {}).get('name')
        key = detail.get('object', {}).get('key')

        if not bucket or not key:
            log_json("error", "missing_bucket_or_key", bucket=bucket, key=key)
            return {"status": "error", "message": "Missing bucket or key"}

        log_json("info", "processing_object", bucket=bucket, key=key)

        # Download JSON from S3
        obj = s3.get_object(Bucket=bucket, Key=key)
        raw_data = obj['Body'].read().decode('utf-8')
        event_data = json.loads(raw_data, parse_float=Decimal)
        log_json("debug", "parsed_event_data", event_data=event_data)

        # Validate required fields
        required_fields = ['plate', 'timestamp', 'color', 'location']
        for field in required_fields:
            if field not in event_data:
                log_json("error", "missing_required_field", field=field)
                return {"status": "error", "message": f"Missing field: {field}"}

        # Prepare and write DynamoDB item
        table = dynamodb.Table(VEHICLE_TABLE_NAME)
        item = {
            'plate': event_data['plate'],
            'timestamp': event_data['timestamp'],
            'color': event_data['color'],
            'location': event_data['location']
        }
        if 'camera_id' in event_data:
            item['camera_id'] = event_data['camera_id']
        if 'snapshot_path' in event_data:
            item['snapshot_path'] = event_data['snapshot_path']

        log_json("info", "writing_vehicle_metadata", table=VEHICLE_TABLE_NAME, plate=item.get('plate'))
        response = table.put_item(Item=item)
        log_json("info", "processed_plate", plate=event_data['plate'], ddb_status=response.get('ResponseMetadata', {}).get('HTTPStatusCode'))

        return {"status": "success", "plate": event_data['plate'], "timestamp": event_data['timestamp']}

    except Exception as e:
        error_message = f"Error processing event: {str(e)}"
        log_json("error", "handler_exception", error=str(e), traceback=traceback.format_exc())
        return {"status": "error", "message": error_message}
