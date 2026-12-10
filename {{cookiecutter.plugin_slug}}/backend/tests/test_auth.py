import asyncio
import base64
import json
import uuid

import pytest
from starlette.datastructures import Headers

from fp_plugin_api.auth import claims, member, proof
from fp_plugin_api.fault import Fault
from fp_plugin_api.plugin import PERMISSION, PLUGIN

ALICE = "7d1f8a52-6c0e-4f7e-9b1e-2f5d4c3b2a10"


def token(body: dict) -> str:
    return "e30." + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=") + ".c2ln"


def code(action) -> str | None:
    try:
        action()
    except Fault as fault:
        return fault.code
    return None


def test_accepts_one_bearer_proof():
    assert proof(Headers({"authorization": "Bearer a.b.c"})) == "a.b.c"


def test_rejects_missing_duplicate_non_bearer_or_cookie_credentials():
    assert code(lambda: proof(Headers({}))) == "UNAUTHENTICATED"
    duplicate = Headers(raw=[(b"authorization", b"Bearer a.b.c"), (b"authorization", b"Bearer d.e.f")])
    assert code(lambda: proof(duplicate)) == "UNAUTHENTICATED"
    assert code(lambda: proof(Headers({"authorization": "Bearer a.b.c", "cookie": "s=1"}))) == "UNAUTHENTICATED"
    assert code(lambda: proof(Headers({"authorization": "Basic a.b.c"}))) == "UNAUTHENTICATED"
    assert code(lambda: proof(Headers({"authorization": "Bearer " + "a" * 4097}))) == "UNAUTHENTICATED"


def test_reads_claims_from_a_three_part_proof():
    assert claims(token({"sub": ALICE, "organization_id": "org-1"})).organization == "org-1"
    assert code(lambda: claims("only.two")) == "UNAUTHENTICATED"
    assert code(lambda: claims(token({"sub": "not-a-uuid", "organization_id": "org-1"}))) == "UNAUTHENTICATED"


def test_asks_authorization_about_this_plugins_route_and_permission():
    asked = []

    async def authority(proof_, action, resource):
        asked.append((proof_, action, resource.to_wire()))
        return True

    headers = Headers({"authorization": "Bearer " + token({"sub": ALICE, "organization_id": "org-1"})})
    who = asyncio.run(member(authority, headers))
    assert (who.organization, who.subject) == ("org-1", uuid.UUID(ALICE))
    assert asked[0][1:] == (PERMISSION, {"organizationId": "org-1", "owner": PLUGIN, "type": "platform.route",
                                         "id": "api", "capabilityVersion": "1.0.0"})


def test_a_deny_is_forbidden():
    async def deny(*_):
        return False

    headers = Headers({"authorization": "Bearer " + token({"sub": ALICE, "organization_id": "org-1"})})
    with pytest.raises(Fault) as raised:
        asyncio.run(member(deny, headers))
    assert raised.value.code == "FORBIDDEN"
