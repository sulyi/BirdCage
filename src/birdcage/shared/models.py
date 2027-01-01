"""Shared lifecycle and infrastructure models."""

from enum import StrEnum


class LifecycleState(StrEnum):
    STANDBY = "STANDBY"
    STARTING = "STARTING"
    READY = "READY"
    STOPPING = "STOPPING"
    FAILED = "FAILED"


class ReservationStatus(StrEnum):
    ACTIVE = "active"
    RELEASING = "releasing"


LIFECYCLE_TRANSITIONS: dict[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.STANDBY: frozenset({LifecycleState.STARTING}),
    LifecycleState.STARTING: frozenset(
        {LifecycleState.READY, LifecycleState.FAILED, LifecycleState.STANDBY}
    ),
    LifecycleState.READY: frozenset(
        {LifecycleState.STOPPING, LifecycleState.FAILED}
    ),
    LifecycleState.STOPPING: frozenset({LifecycleState.STANDBY, LifecycleState.FAILED}),
    LifecycleState.FAILED: frozenset({LifecycleState.STANDBY, LifecycleState.STARTING}),
}


def validate_lifecycle_transition(
    current: LifecycleState,
    target: LifecycleState,
) -> None:
    if target not in LIFECYCLE_TRANSITIONS[current]:
        raise ValueError(f"Invalid lifecycle transition: {current} -> {target}")
