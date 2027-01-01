"""AWS Lambda entry point for public health reporting."""

import json
import os
from typing import Any

import boto3

from birdcage.control_plane.health import health_response
from birdcage.shared.models import LifecycleState

dynamodb = boto3.resource("dynamodb")
infrastructure = dynamodb.Table(os.environ["INFRASTRUCTURE_TABLE_NAME"])


def handler(_event: dict[str, Any], _context: Any) -> dict[str, Any]:
    record = infrastructure.get_item(Key={"id": "current"}).get("Item")
    state = LifecycleState(record["lifecycle_state"]) if record else LifecycleState.STANDBY
    status, body, headers = health_response(state)
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", **headers},
        "body": json.dumps(body),
    }
