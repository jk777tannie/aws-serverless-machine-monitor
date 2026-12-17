"""Lambda handlers for the machine monitoring API (API Gateway HTTP API, payload v2)."""
import json
import os
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

from risk import assess

# name -> (minimum, maximum), taken from the input ranges of the R-Shiny app
FIELDS = {
    "temperature_c": (-20, 150),
    "vibration_mms": (-20, 35),
    "last_maintenance_days_ago": (0, 365),
    "error_codes_last_30_days": (0, 15),
    "remaining_useful_life_days": (0, 1200),
}


def _table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=lambda o: float(o) if isinstance(o, Decimal) else str(o)),
    }


def _validate(body: dict) -> list:
    errors = []
    machine_id = body.get("machine_id")
    if not isinstance(machine_id, str) or not machine_id.strip():
        errors.append("machine_id must be a non-empty string")
    for name, (low, high) in FIELDS.items():
        value = body.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{name} must be a number")
        elif not low <= value <= high:
            errors.append(f"{name} must be between {low} and {high}")
    return errors


def post_reading(event, context):
    """POST /readings: validate, assess and store one reading."""
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"errors": ["body must be valid JSON"]})
    if not isinstance(body, dict):
        return _response(400, {"errors": ["body must be a JSON object"]})

    errors = _validate(body)
    if errors:
        return _response(400, {"errors": errors})

    result = assess(body)
    item = {
        "machine_id": body["machine_id"].strip(),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        **{name: Decimal(str(body[name])) for name in FIELDS},
        **result,
    }
    _table().put_item(Item=item)
    return _response(201, item)


def get_readings(event, context):
    """GET /machines/{machine_id}/readings?limit=N: newest readings first."""
    machine_id = (event.get("pathParameters") or {}).get("machine_id")
    if not machine_id:
        return _response(400, {"errors": ["machine_id is required"]})

    raw_limit = (event.get("queryStringParameters") or {}).get("limit", "10")
    if not raw_limit.isdigit() or not 1 <= int(raw_limit) <= 100:
        return _response(400, {"errors": ["limit must be a whole number from 1 to 100"]})

    out = _table().query(
        KeyConditionExpression=Key("machine_id").eq(machine_id),
        ScanIndexForward=False,
        Limit=int(raw_limit),
    )
    return _response(200, {"machine_id": machine_id, "readings": out["Items"]})
