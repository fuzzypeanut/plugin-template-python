import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from fp_plugin_api.fault import Fault
from fp_plugin_api.readiness import challenge, readiness_key, readiness_proof


def decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def test_readiness_proof_is_signed_and_bound_to_the_challenge():
    pkcs8 = Ed25519PrivateKey.generate().private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    key = readiness_key(pkcs8)
    jti = "00000000-0000-0000-0000-000000000007"
    message, signature = readiness_proof(key, "fp.workload.abc", jti, 1000).rsplit(".", 1)
    key.public_key().verify(decode(signature), message.encode())
    claims = json.loads(decode(message.split(".")[1]))
    assert (claims["jti"], claims["iss"], claims["sub"], claims["aud"], claims["exp"]) == (
        jti, "fp.workload.abc", "fp.workload.abc", "fp.identity", 1005)


def test_accepts_only_a_uuid_challenge():
    assert challenge(b'{"challenge":"6F1C2B9E-0D4A-4C1E-9A57-3B8E2D7F4A10"}') == "6f1c2b9e-0d4a-4c1e-9a57-3b8e2d7f4a10"
    extra = b'{"challenge":"6f1c2b9e-0d4a-4c1e-9a57-3b8e2d7f4a10","x":1}'
    for bad in [b'{"challenge":"nope"}', b'{"challenge":7}', extra]:
        with pytest.raises(Fault):
            challenge(bad)
