"""API-key validation and JWT issuance."""

import hashlib
import time
from dataclasses import dataclass
from typing import Any

import jwt


@dataclass(frozen=True)
class Tenant:
    client_id: str
    api_key_hash: str
    active: bool = True
    max_concurrent_conversations: int = 1


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def issue_access_token(
    tenant: Tenant,
    signing_key: str,
    *,
    issuer: str,
    audience: str,
    lifetime_seconds: int = 900,
    now: int | None = None,
) -> str:
    if not tenant.active:
        raise PermissionError("Client credential is inactive")

    issued_at = now if now is not None else int(time.time())
    claims: dict[str, Any] = {
        "sub": tenant.client_id,
        "client_id": tenant.client_id,
        "scope": "inference",
        "iss": issuer,
        "aud": audience,
        "iat": issued_at,
        "exp": issued_at + lifetime_seconds,
    }
    return jwt.encode(claims, signing_key, algorithm="RS256")
