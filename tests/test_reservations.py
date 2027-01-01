from birdcage.gateway.reservations import SlotAllocator


def test_reservation_is_private_to_client() -> None:
    allocator = SlotAllocator(4, ttl_seconds=30, now=lambda: 100)
    allocator.allocate(
        conversation_id="conv-1",
        client_id="client-a",
        lifecycle_generation=1,
        client_limit=2,
    )

    try:
        allocator.allocate(
            conversation_id="conv-1",
            client_id="client-b",
            lifecycle_generation=1,
            client_limit=2,
        )
    except PermissionError:
        pass
    else:
        raise AssertionError("A different tenant acquired another tenant's conversation")


def test_expired_reservation_is_reused() -> None:
    clock = [100.0]
    allocator = SlotAllocator(1, ttl_seconds=10, now=lambda: clock[0])
    first = allocator.allocate(
        conversation_id="conv-1",
        client_id="client-a",
        lifecycle_generation=1,
        client_limit=2,
    )
    clock[0] = 111

    second = allocator.allocate(
        conversation_id="conv-2",
        client_id="client-b",
        lifecycle_generation=1,
        client_limit=2,
    )
    assert second.cache_slot == first.cache_slot
