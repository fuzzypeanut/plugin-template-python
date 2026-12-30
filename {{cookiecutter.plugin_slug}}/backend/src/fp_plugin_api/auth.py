"""Request authorization. Every application request must pass `member` before it touches data.

The Gateway authenticates the browser session and forwards one scoped delegation proof as
`Authorization: Bearer <proof>`. The plugin never trusts that proof on its own: it asks the
platform Authorization service, which verifies the signature, expiry, organization, route and
current policy for this exact proof. Only after an `allow` does the plugin use the claims.
"""
import asyncio
import base64
import binascii
import json
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass

from fuzzypeanut_sdk import ApiError, Client, ResourceReference
from starlette.datastructures import Headers

from .fault import Fault
from .plugin import PERMISSION, PLUGIN, ROUTE


@dataclass(frozen=True)
class Member:
    """The authenticated member a request acts for, valid only after Authorization allowed it."""
    organization: str
    subject: uuid.UUID


# Asks Authorization whether this proof may perform the action on the resource.
Authority = Callable[[str, str, ResourceReference], Awaitable[bool]]


def proof(headers: Headers) -> str:
    """Extract exactly one bearer proof. Cookies must never reach a workload; reject them."""
    values = headers.getlist("authorization")
    if len(values) != 1 or "cookie" in headers or not values[0].startswith("Bearer "):
        raise Fault("UNAUTHENTICATED")
    token = values[0].removeprefix("Bearer ")
    if not token or len(token) > 4096:
        raise Fault("UNAUTHENTICATED")
    return token


def claims(token: str) -> Member:
    """Read the unverified claims, only to know what to ask Authorization about."""
    parts = token.split(".")
    if len(parts) != 3:
        raise Fault("UNAUTHENTICATED")
    try:
        body = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        organization, subject = body["organization_id"], uuid.UUID(body["sub"])
    except (binascii.Error, ValueError, KeyError, TypeError, AttributeError):
        raise Fault("UNAUTHENTICATED") from None
    if not isinstance(organization, str) or not organization:
        raise Fault("UNAUTHENTICATED")
    return Member(organization, subject)


async def member(authority: Authority, headers: Headers, route: str = ROUTE, permission: str = PERMISSION) -> Member:
    """Verify the delegation with the platform and return the member it authorizes.
    `route` and `permission` are those of the route registration in plugin.json that the handler is mounted under."""
    token = proof(headers)
    who = claims(token)
    resource = ResourceReference(organizationId=who.organization, owner=PLUGIN, type="platform.route", id=route,
                                 capabilityVersion="1.0.0")
    if not await authority(token, permission, resource):
        raise Fault("FORBIDDEN")
    return who


_proof: ContextVar[str] = ContextVar("proof")


def platform_authority(origin: str, cafile: str) -> Authority:
    """The real Authority: the FuzzyPeanut SDK over HTTPS, trusting only the provisioned CA.

    The SDK refuses redirects and environment proxies. A 401 or 403 means no; anything else that is not
    a valid decision fails closed as UNAVAILABLE. The SDK is blocking, so each check runs in a worker
    thread; the proof travels in a context variable that is local to that call.
    """
    client = Client(origin, _proof.get, cafile=cafile)

    def check(token: str, action: str, resource: ResourceReference) -> bool:
        _proof.set(token)
        try:
            return client.authorization(action, resource)
        except ApiError as error:
            raise Fault("FORBIDDEN" if error.status in (401, 403) else "UNAVAILABLE") from None
        except Exception:
            raise Fault("UNAVAILABLE") from None

    async def ask(token: str, action: str, resource: ResourceReference) -> bool:
        return await asyncio.to_thread(check, token, action, resource)

    return ask
