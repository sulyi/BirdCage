"""Inference gateway HTTP application."""

import os
from collections.abc import AsyncIterator
from uuid import uuid4

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from jwt import PyJWKClient

from birdcage.gateway.colibri import HttpColibriAdapter
from birdcage.gateway.reservations import SlotAllocator

app = FastAPI(title="BirdCage Inference Gateway")
allocator = SlotAllocator(
    int(os.getenv("COLIBRI_KV_SLOTS", "4")),
    ttl_seconds=int(os.getenv("CONVERSATION_TTL_SECONDS", "1800")),
)
colibri = HttpColibriAdapter(os.getenv("COLIBRI_BASE_URL", "http://colibri:8080"))
lifecycle_generation = int(os.getenv("LIFECYCLE_GENERATION", "1"))


def verify_client(
    authorization: str = Header(..., alias="Authorization"),
) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    jwks_url = os.getenv("JWT_JWKS_URL")
    if jwks_url:
        signing_key = PyJWKClient(jwks_url).get_signing_key_from_jwt(token).key
    else:
        signing_key = os.getenv("JWT_PUBLIC_KEY")
        if not signing_key:
            raise HTTPException(status_code=500, detail="JWT verification is not configured")

    try:
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            issuer=os.getenv("JWT_ISSUER"),
            audience=os.getenv("JWT_AUDIENCE"),
        )
    except jwt.PyJWTError as error:
        raise HTTPException(status_code=401, detail="Invalid access token") from error

    client_id = claims.get("sub")
    if not isinstance(client_id, str) or not client_id:
        raise HTTPException(status_code=401, detail="Invalid subject claim")
    return client_id


@app.get("/health")
async def health() -> dict:
    if await colibri.health():
        return {"status": "ready"}
    return {"status": "starting"}


@app.get("/models")
async def models() -> dict:
    return {"models": []}


@app.post("/inference")
async def inference(request: Request, client_id: str = Depends(verify_client)) -> StreamingResponse:
    body = await request.json()
    conversation_id = body.get("conversation_id")
    if not isinstance(conversation_id, str) or not conversation_id:
        raise HTTPException(status_code=400, detail="conversation_id is required")

    try:
        reservation = allocator.allocate(
            conversation_id=conversation_id,
            client_id=client_id,
            lifecycle_generation=lifecycle_generation,
            client_limit=int(body.get("client_limit", 2)),
        )
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=429, detail=str(error)) from error

    request_id = str(uuid4())
    allocator.mark_active(conversation_id)

    async def stream() -> AsyncIterator[str]:
        try:
            async for line in colibri.stream(reservation.cache_slot, body):
                yield f"data: {line}\n\n"
        finally:
            allocator.mark_inactive(conversation_id)
            allocator.renew(conversation_id, client_id)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"X-BirdCage-Request-ID": request_id},
    )
