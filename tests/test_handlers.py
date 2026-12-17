import json
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import handlers  # noqa: E402
from risk import assess  # noqa: E402

GOOD = {
    "machine_id": "press-01",
    "temperature_c": 60,
    "vibration_mms": 10,
    "last_maintenance_days_ago": 90,
    "error_codes_last_30_days": 3,
    "remaining_useful_life_days": 200,
}
RISKY = {**GOOD, "temperature_c": 95, "vibration_mms": 25, "error_codes_last_30_days": 9}


@pytest.fixture(autouse=True)
def aws_table(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("TABLE_NAME", "readings")
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="readings",
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": "machine_id", "AttributeType": "S"},
                {"AttributeName": "recorded_at", "AttributeType": "S"},
            ],
            KeySchema=[
                {"AttributeName": "machine_id", "KeyType": "HASH"},
                {"AttributeName": "recorded_at", "KeyType": "RANGE"},
            ],
        )
        yield


def post(body):
    return handlers.post_reading({"body": json.dumps(body)}, None)


def get(machine_id, limit=None):
    event = {"pathParameters": {"machine_id": machine_id}}
    if limit is not None:
        event["queryStringParameters"] = {"limit": str(limit)}
    return handlers.get_readings(event, None)


def test_healthy_reading_is_stored_as_low_risk():
    r = post(GOOD)
    assert r["statusCode"] == 201
    body = json.loads(r["body"])
    assert body["risk_level"] == "low"
    assert body["flags"] == []


def test_risky_reading_is_flagged_high():
    body = json.loads(post(RISKY)["body"])
    assert body["risk_level"] == "high"
    assert {"high_temperature", "high_vibration", "elevated_error_codes"} <= set(body["flags"])


def test_stored_readings_come_back_newest_first():
    post(GOOD)
    post(RISKY)
    out = json.loads(get("press-01")["body"])
    assert len(out["readings"]) == 2
    assert out["readings"][0]["risk_level"] == "high"  # the most recent post


def test_limit_is_respected():
    for _ in range(3):
        post(GOOD)
    assert len(json.loads(get("press-01", limit=2)["body"])["readings"]) == 2


def test_unknown_machine_returns_empty_list():
    assert json.loads(get("nope")["body"])["readings"] == []


@pytest.mark.parametrize(
    "change",
    [
        {"machine_id": ""},
        {"temperature_c": 500},
        {"vibration_mms": "hot"},
        {"error_codes_last_30_days": True},
    ],
)
def test_invalid_input_is_rejected(change):
    r = post({**GOOD, **change})
    assert r["statusCode"] == 400
    assert json.loads(r["body"])["errors"]


def test_missing_field_is_rejected():
    bad = {k: v for k, v in GOOD.items() if k != "temperature_c"}
    assert post(bad)["statusCode"] == 400


def test_malformed_json_is_rejected():
    assert handlers.post_reading({"body": "{not json"}, None)["statusCode"] == 400


@pytest.mark.parametrize("limit", ["0", "101", "abc"])
def test_bad_limit_is_rejected(limit):
    assert get("press-01", limit=limit)["statusCode"] == 400


@pytest.mark.parametrize(
    "reading,level",
    [
        (GOOD, "low"),
        ({**GOOD, "temperature_c": 90}, "moderate"),
        ({**GOOD, "temperature_c": 90, "vibration_mms": 20, "error_codes_last_30_days": 6}, "high"),
    ],
)
def test_risk_levels(reading, level):
    assert assess(reading)["risk_level"] == level
