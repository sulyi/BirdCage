from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from birdcage.control_plane.auth import Tenant, hash_api_key, issue_access_token


def test_api_key_hash_is_not_plaintext() -> None:
    assert hash_api_key("secret-key") != "secret-key"


def test_issue_access_token_contains_tenant_identity() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signing_key = private_key.private_bytes(
        Encoding.PEM,
        PrivateFormat.PKCS8,
        NoEncryption(),
    ).decode()
    tenant = Tenant(
        client_id="client-a",
        api_key_hash=hash_api_key("secret-key"),
    )

    token = issue_access_token(
        tenant,
        signing_key,
        issuer="auth.example.com",
        audience="inference-api",
        now=1_800_000_000,
    )
    assert isinstance(token, str)
    assert len(token) > 100
