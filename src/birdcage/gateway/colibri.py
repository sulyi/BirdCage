"""Colibri client behind a stable gateway adapter."""

from collections.abc import AsyncIterator
from typing import Protocol

import httpx


class ColibriAdapter(Protocol):
    async def health(self) -> bool: ...

    async def stream(
        self,
        cache_slot: int,
        payload: dict,
    ) -> AsyncIterator[str]: ...

    async def cancel(self, request_id: str) -> None: ...


class HttpColibriAdapter:
    """HTTP adapter for the locally validated Colibri deployment."""

    def __init__(self, base_url: str, timeout_seconds: float = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def health(self) -> bool:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{self.base_url}/health")
            return response.status_code == 200

    async def stream(
        self,
        cache_slot: int,
        payload: dict,
    ) -> AsyncIterator[str]:
        request_payload = {**payload, "cache_slot": cache_slot}
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/generate",
                json=request_payload,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        yield line

    async def cancel(self, request_id: str) -> None:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"{self.base_url}/cancel",
                json={"request_id": request_id},
            )
