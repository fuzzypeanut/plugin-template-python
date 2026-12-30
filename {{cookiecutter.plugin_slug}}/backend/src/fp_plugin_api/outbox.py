"""The example of a used service: this plugin sends test messages to applications that receive email.

It uses the platform interface fp.mail.receiver with `"providers": "many"`, so an administrator chooses among all
applications that provide it. The pattern for every call without a member:

1. The page finds the providers and their destinations, and an administrator requests a grant there. The grant
   works only after it is confirmed in the Administrative Shell.
2. A message is stored first and sent by a worker, so nothing is lost when the other application is away.
3. The same message keeps the same deliveryId, so repeating it after a lost answer has one effect.

The plugin starts, stays healthy and keeps its work when no provider exists or answers.
"""
import asyncio
import hashlib
import json
import logging
import re
import uuid
from dataclasses import dataclass

from fuzzypeanut_sdk.services import Refused, ServiceError, Services, Unknown, retry_pause
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .auth import member
from .fault import Fault, body, guarded, strict_object
from .greeting import validate
from .plugin import PLUGIN

INTERFACE, MAJOR = "fp.mail.receiver", 1
WORKERS = 2
IDLE_SECONDS = 2
# Longer than one call can take, so that a second worker never repeats a call that still runs.
CLAIM_SECONDS = 60
MAX_PAUSE_SECONDS = 86400
CODE = re.compile(r"[A-Z][A-Z_]{0,63}")  # As in the contract. PostgreSQL could not store every text.
log = logging.getLogger("fp_plugin_api")


def identifier(value: object) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise Fault("INVALID_REQUEST") from None


def delivery(row) -> bytes:
    """The request body, the same for every attempt."""
    text = row["body"]
    return json.dumps({
        "deliveryId": str(row["id"]), "contentDigest": hashlib.sha256(text.encode()).hexdigest(),
        "messageId": str(row["id"]), "routeId": str(row["grant_id"]), "routeRevision": 1,
        "receivedAt": row["created_at"].isoformat(), "test": True, "hops": 0,
        "envelope": {"routedAddress": "example@plugin.invalid"}, "headers": {"subject": "Test message"},
        "security": {"senderVerified": False, "checks": []},
        "text": {"value": text, "bytes": len(text.encode())}, "attachments": [], "attachmentsOmitted": False,
    }).encode()


def outcome(message: uuid.UUID, status: int, value: object) -> tuple[str, str | None]:
    """The new state and code for an answer of the provider."""
    value = value if isinstance(value, dict) else {}
    code = value.get("code")
    code = code if isinstance(code, str) and CODE.fullmatch(code) else "UNEXPECTED_ANSWER"
    if status == 200 and value.get("deliveryId") == str(message) and value.get("disposition") in (
            "accepted", "already-accepted"):
        return "accepted", None
    if status in (409, 422):
        return "failed", code
    if status == 404:
        return "held", code
    return "queued", code


def asked_pause(header: str | None, value: object) -> int:
    """The pause in seconds that the provider asked for, in the body or the header, or 0."""
    body_value = value.get("retryAfterSeconds") if isinstance(value, dict) else None
    stated = [int(header)] if header and header.isascii() and header.isdigit() and len(header) < 10 else []
    stated += [body_value] if type(body_value) is int and body_value > 0 else []
    return min(max(stated, default=0), MAX_PAUSE_SECONDS)


@dataclass(frozen=True)
class Result:
    state: str
    code: str | None
    pause: float
    # The provider may have stored the message although nobody knows.
    uncertain: bool = False


async def attempt(services: Services, row) -> Result:
    """Send one message once: its new state, a code, and the pause before the next attempt."""
    try:
        answer = await asyncio.to_thread(services.call, str(row["grant_id"]), "POST", "/deliveries",
                                         body=delivery(row), content_type="application/json")
    except ServiceError as error:
        # A decision is final, except that a requested grant can still be confirmed. After anything else, also after
        # a lost answer, this interface allows a repeat with the same deliveryId.
        state = "held" if isinstance(error, Refused) and error.code != "NOT_CONFIRMED" else "queued"
        return Result(state, error.code, retry_pause(row["attempts"], error), isinstance(error, Unknown))
    try:
        value = answer.json()
    except ValueError:
        value = None
    state, code = outcome(row["id"], answer.status, value)
    pause = max(retry_pause(row["attempts"]), asked_pause(answer.retry_after, value))
    return Result(state, code, pause, code == "UNEXPECTED_ANSWER")


async def step(db, services: Services) -> bool:
    """Take one due message, send it and store the result. False when there is none.
    A message that is still marked as being sent had an attempt without a stored result, so it may have arrived."""
    row = await db.fetchrow(
        f"""UPDATE outbox SET attempts = attempts + 1, sending = true, uncertain = uncertain OR sending,
               due_at = clock_timestamp() + interval '{CLAIM_SECONDS} seconds'
           WHERE (organization, id) = (SELECT organization, id FROM outbox
               WHERE state = 'queued' AND due_at <= clock_timestamp()
               ORDER BY due_at LIMIT 1 FOR UPDATE SKIP LOCKED)
           RETURNING organization, id, grant_id, body, created_at, attempts""")  # noqa: S608 - a constant
    if row is None:
        return False
    result = await attempt(services, row)
    # Nothing is given up without a person: after its time, a message is held.
    await db.execute(
        """UPDATE outbox SET
               state = CASE WHEN $4 = 'queued' AND try_until < clock_timestamp() THEN 'held' ELSE $4 END,
               code = $5, due_at = clock_timestamp() + make_interval(secs => $6),
               sending = false, uncertain = $4 <> 'accepted' AND (uncertain OR $7)
           WHERE organization = $1 AND id = $2 AND attempts = $3""",
        row["organization"], row["id"], row["attempts"], result.state, result.code, result.pause, result.uncertain)
    return True


async def work(db, services: Services) -> None:
    """Send due messages until the plugin stops. A failure here never stops the plugin."""
    while True:
        try:
            if await step(db, services):
                continue
        except Exception as error:
            log.warning("sending failed: %s", type(error).__name__)
        await asyncio.sleep(IDLE_SECONDS)


async def grant_state(services: Services, grant: uuid.UUID, provider: str, destination: str) -> tuple[str, str | None]:
    """The state of a grant now. A grant for anything else than this provider and destination counts as unknown:
    the ID came from a page, and an ID alone says nothing about what the grant is for."""
    states = await asyncio.to_thread(services.grant_states, [str(grant)])
    found = states.grants[0]
    # Every grant has the direction "call". Compare found.directions too if your plugin needs "return".
    if (found.consumer, found.provider, found.interface, found.major, found.destination_id) != (
            PLUGIN, provider, INTERFACE, MAJOR, destination):
        return "unknown", "GRANT_UNKNOWN"
    return found.state, found.reason


@guarded
async def overview(request: Request) -> Response:
    """The organization's connection, with the state of its grant now, the messages that wait for a
    person (the oldest first), and the newest others."""
    state = request.app.state
    who = await member(state.authority, request.headers)
    chosen = await state.db.fetchrow(
        "SELECT grant_id, provider, destination FROM connection WHERE organization = $1", who.organization)
    connection = None
    if chosen:
        try:
            grant, reason = await grant_state(state.services, chosen["grant_id"], chosen["provider"],
                                              chosen["destination"])
        except ServiceError as error:
            grant, reason = None, error.code  # Says nothing about the grant.
        connection = {"provider": chosen["provider"], "destination": chosen["destination"],
                      "state": grant, "reason": reason}
    rows = await state.db.fetch(
        """(SELECT id, body, state, code, attempts, uncertain FROM outbox WHERE organization = $1 AND state = 'held'
               ORDER BY created_at, id LIMIT 100)
           UNION ALL
           (SELECT id, body, state, code, attempts, uncertain FROM outbox WHERE organization = $1 AND state <> 'held'
               ORDER BY created_at DESC, id LIMIT 20)""", who.organization)
    return JSONResponse({"connection": connection, "messages": [
        {"id": str(row["id"]), "text": row["body"], "state": row["state"], "code": row["code"],
         "attempts": row["attempts"], "mayHaveArrived": row["uncertain"]} for row in rows]})


@guarded
async def connect(request: Request) -> Response:
    """Remember which grant the organization uses. The grant is the authority; this is only the choice, and it decides
    which application receives the organization's new messages. In your plugin, give it its own route and permission if
    not every member may choose (skill add-permission)."""
    state = request.app.state
    who = await member(state.authority, request.headers)
    value = strict_object(await body(request), "grantId", "provider", "destination")
    grant = identifier(value["grantId"])
    if not all(isinstance(value[name], str) and 0 < len(value[name]) <= 128 and value[name].isascii()
               and value[name].isprintable() for name in ("provider", "destination")):
        raise Fault("INVALID_REQUEST")
    try:
        known, reason = await grant_state(state.services, grant, value["provider"], value["destination"])
    except ServiceError as error:
        log.warning("the state of a grant is unavailable: %s %s", error.kind, error.code)
        raise Fault("UNAVAILABLE") from None
    if known in ("unknown", "withdrawn"):
        raise Fault("INVALID_REQUEST")
    await state.db.execute(
        """INSERT INTO connection (organization, grant_id, provider, destination) VALUES ($1, $2, $3, $4)
           ON CONFLICT (organization) DO UPDATE SET grant_id = EXCLUDED.grant_id, provider = EXCLUDED.provider,
               destination = EXCLUDED.destination""", who.organization, grant, value["provider"], value["destination"])
    return JSONResponse({"provider": value["provider"], "destination": value["destination"],
                         "state": known, "reason": reason})


@guarded
async def submit(request: Request) -> Response:
    """Store one message for sending. The page chooses the ID, so repeating the request sends nothing twice."""
    state = request.app.state
    who = await member(state.authority, request.headers)
    message = identifier(request.path_params["message"])
    text = validate(strict_object(await body(request), "text")["text"])
    # The message keeps the grant of this moment. A later choice never redirects a waiting message.
    await state.db.execute(
        """INSERT INTO outbox (organization, id, grant_id, body)
           SELECT organization, $2, grant_id, $3 FROM connection WHERE organization = $1
           ON CONFLICT (organization, id) DO NOTHING""", who.organization, message, text)
    row = await state.db.fetchrow("SELECT body, state FROM outbox WHERE organization = $1 AND id = $2",
                                  who.organization, message)
    if row is None or row["body"] != text:  # No connection yet, or the ID was used for another text.
        raise Fault("INVALID_REQUEST")
    return JSONResponse({"id": str(message), "state": row["state"]})


@guarded
async def decide(request: Request) -> Response:
    """What a person decides about a held message: try it again, or give it up. Trying again keeps the grant and the
    deliveryId, so it has one effect also when an earlier attempt arrived after all."""
    state = request.app.state
    who = await member(state.authority, request.headers)
    message = identifier(request.path_params["message"])
    wanted = strict_object(await body(request), "state")["state"]
    if wanted not in ("queued", "discarded"):
        raise Fault("INVALID_REQUEST")
    changed = await state.db.fetchval(
        """UPDATE outbox SET state = $3, due_at = clock_timestamp(), try_until = clock_timestamp() + interval '7 days'
           WHERE organization = $1 AND id = $2 AND state = 'held' RETURNING state""",
        who.organization, message, wanted)
    if changed is None:
        raise Fault("INVALID_REQUEST")
    return JSONResponse({"id": str(message), "state": changed})
