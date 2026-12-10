"""The controller's readiness challenge. The workload answers with a short-lived EdDSA proof bound to
its workload identity; Identity verifies it, and the plugin is activated only after that succeeds."""
import base64
import json
import uuid

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_der_private_key

from .fault import Fault, strict_object


def readiness_key(pkcs8: bytes) -> Ed25519PrivateKey:
    key = load_der_private_key(pkcs8, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("The readiness key must be Ed25519")
    return key


def challenge(data: bytes) -> str:
    """Parse `{"challenge": "<uuid>"}` and nothing else."""
    value = strict_object(data, "challenge")["challenge"]
    if isinstance(value, str):
        try:
            return str(uuid.UUID(value))
        except ValueError:
            pass
    raise Fault("INVALID_REQUEST")


def readiness_proof(key: Ed25519PrivateKey, principal: str, jti: str, now: int) -> str:
    def encode(value: object) -> str:
        raw = value if isinstance(value, bytes) else json.dumps(value, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")
    message = encode({"alg": "EdDSA", "typ": "JWT"}) + "." + encode({
        "iss": principal, "sub": principal, "aud": "fp.identity", "iat": now, "nbf": now,
        "exp": now + 5, "jti": jti, "scope": "identity:workload-readiness"})
    return message + "." + encode(key.sign(message.encode()))
