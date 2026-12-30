"""Calls between applications (platform contract contracts/services/v1.md).

The FuzzyPeanut SDK signs the proofs, asks Authorization who calls and carries this plugin's own calls. Never verify a
token or sign a proof here. The SDK blocks, so every use runs in a worker thread.
"""
import asyncio
import logging

from fuzzypeanut_sdk.services import Refused, ServiceCall, ServiceError, Services
from starlette.datastructures import Headers

from .fault import Fault

log = logging.getLogger("fp_plugin_api")


async def by_grant(services: Services, headers: Headers, method: str, operation: str, body: bytes,
                   interface: str, major: int, direction: str) -> ServiceCall:
    """The verified call of another application under a grant. No member is involved and none may be assumed.
    `operation` is the path below the offered route with its query, `body` the exact bytes that arrived."""
    tokens = headers.getlist("x-fp-service-call")
    if len(tokens) != 1 or "cookie" in headers:
        raise Fault("UNAUTHENTICATED")
    try:
        call = await asyncio.to_thread(services.verify, tokens[0], method, operation, body,
                                       headers.get("authorization"))
    except Refused:
        raise Fault("FORBIDDEN") from None
    except ServiceError as error:
        log.warning("a call was not verified: %s %s", error.kind, error.code)
        raise Fault("UNAVAILABLE") from None
    if (call.interface, call.major) != (interface, major) or call.grant is None or call.grant.direction != direction:
        raise Fault("FORBIDDEN")
    return call


async def still_allowed(services: Services, call: ServiceCall) -> bool:
    """Whether a lasting effect is still allowed: asks again when the verification is no longer fresh.
    A verification does not say whether this application was disabled meanwhile. If an effect must never follow a
    disabling, for example a payment or a deletion, ask services.grant_states directly before the commit, even when the
    verification is fresh. A short gap up to the commit remains."""
    if call.current:
        return True
    try:
        states = await asyncio.to_thread(services.grant_states, [call.grant.grant_id])
    except ServiceError as error:
        log.warning("the state of a grant is unavailable: %s %s", error.kind, error.code)
        raise Fault("UNAVAILABLE") from None
    return states.allows(call.grant.grant_id)
