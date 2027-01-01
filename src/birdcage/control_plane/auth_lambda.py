"""AWS Lambda entry point for API-key exchange."""

import json
import os
from typing import Any

import boto3

from birdcage.control_plane.auth import Tenant, hash_api_key, issue_access_token

dynamodb = boto3.resource("dynamodb")
secrets = boto3.client("secretsmanager")
clients = dynamodb.Table(os.environ["CLIENT_TABLE_NAME"])
signing_secret = boto3.client("secretsmanager").get_secret_value(
    SecretId=os.environ["SIGNING_KEY_SECRET_NAME"]
)


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return {"statusCode": 400, "body": json.dumps({"message": "Invalid JSON"})}

    api_key = body.get("api_key")
    if not isinstance(api_key, str) or not api_key:
        return {"statusCode": 400, "body": json.dumps({"message": "api_key is required"})}

    result = clients.scan(
        FilterExpression="api_key_hash = :key_hash",
        ExpressionAttributeValues={":key_hash": hash_api_key(api_key)},
        Limit=1,
    )
    records = result.get("Items", [])
    if not records:
        return {"statusCode": 401, "body": json.dumps({"message": "Invalid API key"})}

    record = records[0]
    tenant = Tenant(
        client_id=record["client_id"],
        api_key_hash=record["api_key_hash"],
        active=record.get("active", False),
        max_concurrent_conversations=int(record.get("max_concurrent_conversations", 1)),
    )
    if not tenant.active:
        return {"statusCode": 401, "body": json.dumps({"message": "Credential revoked"})}

    token = issue_access_token(
        tenant,
        signing_secret["SecretString"],
        issuer=os.environ["JWT_ISSUER"],
        audience=os.environ["JWT_AUDIENCE"],
    )
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"access_token": token, "token_type": "Bearer", "expires_in": 900}),
    }
