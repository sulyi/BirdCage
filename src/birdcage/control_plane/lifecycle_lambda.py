"""AWS Lambda entry point for infrastructure lifecycle coordination."""

import json
import os
from datetime import UTC, datetime
from typing import Any

import boto3

from birdcage.shared.models import LifecycleState, validate_lifecycle_transition

dynamodb = boto3.resource("dynamodb")
ec2 = boto3.client("ec2")
ecs = boto3.client("ecs")
infrastructure = dynamodb.Table(os.environ["INFRASTRUCTURE_TABLE_NAME"])


def conditional_state_update(
    expected_generation: int,
    target: LifecycleState,
    **values: Any,
) -> dict[str, Any]:
    record = infrastructure.get_item(Key={"id": "current"}).get("Item", {})
    current = LifecycleState(record.get("lifecycle_state", LifecycleState.STANDBY))
    validate_lifecycle_transition(current, target)

    expression_names = {"#state": "lifecycle_state", "#generation": "lifecycle_generation"}
    expression_values = {
        ":current_generation": expected_generation,
        ":state": target.value,
        ":generation": (
            expected_generation + 1
            if target == LifecycleState.STARTING
            else expected_generation
        ),
        ":updated": datetime.now(UTC).isoformat(),
    }
    update_expression = (
        "SET #state = :state, #generation = :generation, "
        "updated_at = :updated"
    )
    for name, value in values.items():
        expression_names[f"#value_{name}"] = name
        expression_values[f":value_{name}"] = value
        update_expression += f", #value_{name} = :value_{name}"

    infrastructure.update_item(
        Key={"id": "current"},
        UpdateExpression=update_expression,
        ExpressionAttributeNames=expression_names,
        ExpressionAttributeValues=expression_values,
        ConditionExpression="#generation = :current_generation",
        ReturnValues="ALL_NEW",
    )
    target_generation = (
        expected_generation + 1
        if target == LifecycleState.STARTING
        else expected_generation
    )
    return {
        "lifecycle_state": target.value,
        "lifecycle_generation": target_generation,
    }


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    record = infrastructure.get_item(Key={"id": "current"}).get("Item", {})
    state = LifecycleState(record.get("lifecycle_state", LifecycleState.STANDBY))

    if event.get("detail-type") == "EC2 Instance State-change Notification":
        actual = event.get("detail", {}).get("state")
        generation = int(record.get("lifecycle_generation", 0))
        if actual == "terminated" and state in {LifecycleState.STOPPING, LifecycleState.READY}:
            ecs.update_service(
                cluster=os.environ["ECS_CLUSTER_NAME"],
                service=os.environ["ECS_SERVICE_NAME"],
                desiredCount=0,
            )
            return conditional_state_update(generation, LifecycleState.STANDBY)

    if state in {LifecycleState.STANDBY, LifecycleState.FAILED}:
        if state == LifecycleState.FAILED:
            return {"statusCode": 503, "body": json.dumps({"status": "failed"})}

        generation = int(record.get("lifecycle_generation", 0))
        conditional_state_update(generation, LifecycleState.STARTING)
        target_generation = generation + 1

        launch_template = os.environ.get("EC2_LAUNCH_TEMPLATE_ID")
        if launch_template:
            ec2.run_instances(
                LaunchTemplate={"LaunchTemplateId": launch_template, "Version": "$Latest"},
                MinCount=1,
                MaxCount=1,
                TagSpecifications=[
                    {
                        "ResourceType": "instance",
                        "Tags": [
                            {
                                "Key": "BirdCageLifecycleGeneration",
                                "Value": str(target_generation),
                            }
                        ],
                    }
                ],
            )
        return {
            "statusCode": 202,
            "body": json.dumps(
                {"status": "starting", "lifecycle_generation": target_generation}
            ),
        }

    return {
        "statusCode": 202,
        "body": json.dumps(
            {
                "status": state.value.lower(),
                "lifecycle_generation": record.get("lifecycle_generation", 0),
            }
        ),
    }
