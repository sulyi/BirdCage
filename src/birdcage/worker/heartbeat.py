"""Heartbeat process for the GPU EC2 worker."""

import os
import time

import boto3

ec2 = boto3.client("ec2")
sns = boto3.client("sns")


def publish_heartbeat(instance_id: str, generation: int) -> None:
    sns.publish(
        TopicArn=os.environ["HEARTBEAT_TOPIC_ARN"],
        Message=(
            f'{{"instance_id":"{instance_id}",'
            f'"lifecycle_generation":{generation},'
            f'"status":"running"}}'
        ),
    )


def main() -> None:
    instance_id = os.environ["INSTANCE_ID"]
    generation = int(os.environ["LIFECYCLE_GENERATION"])
    interval = int(os.getenv("HEARTBEAT_INTERVAL_SECONDS", "60"))
    while True:
        publish_heartbeat(instance_id, generation)
        time.sleep(interval)


if __name__ == "__main__":
    main()
