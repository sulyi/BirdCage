from birdcage.control_plane.health import health_response
from birdcage.shared.models import LifecycleState


def test_ready_health_response() -> None:
    status, body, headers = health_response(LifecycleState.READY)
    assert status == 200
    assert body == {"status": "ready"}
    assert headers == {}


def test_starting_health_response_includes_retry() -> None:
    status, body, headers = health_response(LifecycleState.STARTING)
    assert status == 202
    assert body["retry_after"] == 15
    assert headers["Retry-After"] == "15"
