"""In-memory and DynamoDB-ready conversation reservation primitives."""

from dataclasses import dataclass
from time import time


@dataclass
class Reservation:
    conversation_id: str
    client_id: str
    cache_slot: int
    allocation_generation: str
    lifecycle_generation: int
    expires_at: float


class SlotAllocator:
    """Allocates a bounded set of KV slots to tenant conversations."""

    def __init__(
        self,
        slot_count: int,
        *,
        ttl_seconds: int = 1800,
        now: object | None = None,
    ) -> None:
        if slot_count < 1:
            raise ValueError("slot_count must be positive")
        self.slot_count = slot_count
        self.ttl_seconds = ttl_seconds
        self._now = now or time
        self._reservations: dict[str, Reservation] = {}
        self._active_generations: set[str] = set()

    def allocate(
        self,
        *,
        conversation_id: str,
        client_id: str,
        lifecycle_generation: int,
        client_limit: int,
    ) -> Reservation:
        self._remove_expired()
        existing = self._reservations.get(conversation_id)
        if existing is not None:
            if existing.client_id != client_id:
                raise PermissionError("Conversation belongs to another client")
            existing.expires_at = self._now() + self.ttl_seconds
            return existing

        tenant_count = sum(
            reservation.client_id == client_id
            for reservation in self._reservations.values()
        )
        if tenant_count >= client_limit:
            raise LookupError("Client conversation limit exceeded")

        occupied = {reservation.cache_slot for reservation in self._reservations.values()}
        available = next((slot for slot in range(self.slot_count) if slot not in occupied), None)
        if available is None:
            raise LookupError("No KV slots available")

        allocation_generation = (
            f"{lifecycle_generation}:{conversation_id}:{int(self._now())}"
        )
        reservation = Reservation(
            conversation_id=conversation_id,
            client_id=client_id,
            cache_slot=available,
            allocation_generation=allocation_generation,
            lifecycle_generation=lifecycle_generation,
            expires_at=self._now() + self.ttl_seconds,
        )
        self._reservations[conversation_id] = reservation
        return reservation

    def renew(self, conversation_id: str, client_id: str) -> Reservation:
        reservation = self._reservations.get(conversation_id)
        if reservation is None or reservation.expires_at <= self._now():
            raise KeyError("Conversation reservation not found")
        if reservation.client_id != client_id:
            raise PermissionError("Conversation belongs to another client")
        reservation.expires_at = self._now() + self.ttl_seconds
        return reservation

    def release(
        self,
        conversation_id: str,
        *,
        allocation_generation: str,
    ) -> bool:
        reservation = self._reservations.get(conversation_id)
        if reservation is None:
            return False
        if reservation.allocation_generation != allocation_generation:
            return False
        if conversation_id in self._active_generations:
            return False
        del self._reservations[conversation_id]
        return True

    def mark_active(self, conversation_id: str) -> None:
        self._active_generations.add(conversation_id)

    def mark_inactive(self, conversation_id: str) -> None:
        self._active_generations.discard(conversation_id)

    def invalidate_generation(self, lifecycle_generation: int) -> None:
        for conversation_id, reservation in list(self._reservations.items()):
            if reservation.lifecycle_generation != lifecycle_generation:
                del self._reservations[conversation_id]

    def _remove_expired(self) -> None:
        now = self._now()
        for conversation_id, reservation in list(self._reservations.items()):
            if reservation.expires_at <= now and conversation_id not in self._active_generations:
                del self._reservations[conversation_id]
