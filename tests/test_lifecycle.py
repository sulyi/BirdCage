import pytest

from birdcage.shared.models import LifecycleState, validate_lifecycle_transition


def test_valid_ready_to_stopping_transition() -> None:
    validate_lifecycle_transition(LifecycleState.READY, LifecycleState.STOPPING)


def test_invalid_standby_to_ready_transition() -> None:
    with pytest.raises(ValueError, match="Invalid lifecycle transition"):
        validate_lifecycle_transition(LifecycleState.STANDBY, LifecycleState.READY)
