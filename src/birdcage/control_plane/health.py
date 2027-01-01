"""Health response helpers."""

from typing import Any

from birdcage.shared.models import LifecycleState


def health_response(state: LifecycleState) -> tuple[int, dict[str, Any], dict[str, str]]:
    if state == LifecycleState.READY:
        return 200, {"status": "ready"}, {}
    if state == LifecycleState.STARTING:
        return 202, {"status": "starting", "retry_after": 15}, {"Retry-After": "15"}
    if state == LifecycleState.FAILED:
        return 503, {"status": "failed", "message": "Inference service unavailable"}, {}
    return 503, {"status": "starting", "retry_after": 15}, {"Retry-After": "15"}
