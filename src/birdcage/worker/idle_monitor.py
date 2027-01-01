"""Reports graceful idle shutdown through the lifecycle control plane."""

import os
import time
from urllib.request import Request, urlopen


def notify_shutdown(coordinator_url: str, instance_id: str, generation: int) -> None:
    body = (
        f'{{"instance_id":"{instance_id}",'
        f'"lifecycle_generation":{generation}}}'
    ).encode()
    request = Request(
        coordinator_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10):
        pass


def main() -> None:
    coordinator_url = os.environ["LIFECYCLE_NOTIFICATION_URL"]
    instance_id = os.environ["INSTANCE_ID"]
    generation = int(os.environ["LIFECYCLE_GENERATION"])
    idle_seconds = int(os.getenv("IDLE_SHUTDOWN_SECONDS", "1200"))

    while True:
        time.sleep(idle_seconds)
        notify_shutdown(coordinator_url, instance_id, generation)
