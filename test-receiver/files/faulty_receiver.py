"""TEST ONLY: the test receiver of the platform's PRD 0099. Never part of a generated plugin.

It is the template's example of a provided service, with faults that a test chooses for each destination. What it does
without a fault is the example's own code. The modes are changed on the route `test` with a permission of its own.
"""
import asyncio
import hashlib
import json
import logging
import re
import uuid

from fuzzypeanut_sdk.services import Refused, ServiceError, Services, retry_pause
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from . import mail_receiver as example
from .auth import member
from .fault import Fault, body, guarded, strict_object
from .plugin import PLUGIN, RECEIVER_ROUTE

ROUTE, PERMISSION = "test", PLUGIN + ".test"
MODES = ("normal", "drop-before", "drop-after", "slow-before", "slow-after", "busy", "reject", "gone",
         "unauthorized-after")
CODES = ("MESSAGE_REJECTED", "ATTACHMENTS_REJECTED", "MESSAGE_TOO_LARGE", "LOOP_DETECTED")
NORMAL = {"mode": "normal", "remaining": None, "seconds": 1, "code": "MESSAGE_REJECTED",
          "maxMessageBytes": example.LIMITS["maxMessageBytes"], "acceptsAttachments": True}
# Unlike the example, this receiver reads the parts back, so it can accept attachments.
example.LIMITS["acceptsAttachments"] = True
# More than the example, so that a slow mode for one destination leaves room for the other. The manifest has the memory.
SLOTS = asyncio.Semaphore(8)
RANGE = 2097152
MAX_ATTACHMENT = 20971520
UPLOADS = asyncio.Semaphore(2)
# The operations of a mail application's submission capability that a test can ask for.
ACTIONS = {"send": ("POST", "/messages"), "state": ("GET", "/messages/{}"), "cancel": ("POST", "/messages/{}/cancel"),
           "resubmit": ("POST", "/messages/{}/resubmit")}
CLAIM_SECONDS = 120
log = logging.getLogger("fp_plugin_api")


class Dropped(Response):
    """Break the connection in the middle of the answer. The caller cannot know what happened."""
    async def __call__(self, scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"1000")]})
        raise ConnectionAbortedError("dropped on purpose")


async def configured(db, organization: str, destination: str) -> dict:
    row = await db.fetchval("SELECT config FROM test_mode WHERE organization = $1 AND destination = $2",
                            organization, destination)
    return json.loads(row) if row else dict(NORMAL)


async def take(db, organization: str, destination: str) -> dict:
    """The mode for this attempt. `remaining` counts attempts at the same moment correctly."""
    async with db.acquire() as connection, connection.transaction():
        row = await connection.fetchval(
            "SELECT config FROM test_mode WHERE organization = $1 AND destination = $2 FOR UPDATE",
            organization, destination)
        if row is None:
            return dict(NORMAL)
        config = json.loads(row)
        if config["remaining"] == 0:
            return {**config, "mode": "normal"}
        if config["remaining"] is not None:
            await connection.execute(
                "UPDATE test_mode SET config = $3::jsonb WHERE organization = $1 AND destination = $2",
                organization, destination, json.dumps({**config, "remaining": config["remaining"] - 1}))
        return config


def is_gone(config: dict) -> bool:
    return config["mode"] == "gone" and config["remaining"] != 0


def described(value: dict, config: dict) -> dict:
    return {**value, "limits": {name: config[name] for name in ("maxMessageBytes", "acceptsAttachments")}}


@guarded
async def destinations(request: Request) -> Response:
    who = await member(request.app.state.authority, request.headers, RECEIVER_ROUTE)
    answer = await example.destinations(request)
    if answer.status_code != 200:
        return answer
    value, items = json.loads(answer.body), []
    for item in value["items"]:
        config = await configured(request.app.state.db, who.organization, item["destinationId"])
        if not is_gone(config):
            items.append(described(item, config))
    return JSONResponse({**value, "items": items})


@guarded
async def destination(request: Request) -> Response:
    who = await member(request.app.state.authority, request.headers, RECEIVER_ROUTE)
    answer = await example.destination(request)
    if answer.status_code != 200:
        return answer
    config = await configured(request.app.state.db, who.organization, request.path_params["destination"])
    if is_gone(config):
        raise Fault("NOT_FOUND")
    return JSONResponse(described(json.loads(answer.body), config))


@guarded
async def check(request: Request) -> Response:
    call = await example.calling(request, "/destination", await body(request))
    config = await configured(request.app.state.db, call.organization_id, call.grant.destination_id)
    if call.grant.destination_id not in example.DESTINATIONS or is_gone(config):
        return example.Refusal("DESTINATION_GONE").response()
    value = await example.state(request.app.state.db, call.organization_id, call.grant.destination_id)
    return JSONResponse(described(value, config))


@guarded
async def deliver(request: Request) -> Response:
    if SLOTS.locked():
        return example.Refusal("RECEIVER_BUSY").response()
    async with SLOTS:
        data = await body(request, example.MAX_DELIVERY)
        call = await example.calling(request, "/deliveries", data)
        db = request.app.state.db
        config = await take(db, call.organization_id, call.grant.destination_id)
        attempt = uuid.uuid4()
        await db.execute(
            """INSERT INTO test_attempt (organization, id, caller, grant_id, destination, mode)
               VALUES ($1, $2, $3, $4, $5, $6)""", call.organization_id, attempt, call.caller_plugin_id,
            uuid.UUID(call.grant.grant_id), call.grant.destination_id, config["mode"])
        delivery, address, outcome = None, None, "FAILED"
        try:
            delivery = example.parse(data)
            address = routed_address(data)
            answer, outcome = await handle(request, call, delivery, data, config)
            return answer
        except example.Refusal as refusal:
            outcome = refusal.code
            return refusal.response()
        finally:
            await db.execute(
                """UPDATE test_attempt SET delivery = $3, outcome = $4, correlation = $5, address = $6
                   WHERE organization = $1 AND id = $2""",
                call.organization_id, attempt, delivery.id if delivery else None, outcome,
                delivery.correlation if delivery else None, address)


def routed_address(data: bytes) -> str | None:
    envelope = json.loads(data).get("envelope")
    address = envelope.get("routedAddress") if isinstance(envelope, dict) else None
    return example.clean(address) if isinstance(address, str) else None


async def handle(request: Request, call, delivery, data: bytes, config: dict) -> tuple[Response, str]:
    """One attempt under the chosen mode: the answer, and what the attempt did for the list of attempts."""
    db, mode = request.app.state.db, config["mode"]
    if mode == "busy":
        return JSONResponse({"code": "RECEIVER_BUSY", "retryAfterSeconds": config["seconds"]}, status_code=503,
                            headers={"Retry-After": str(config["seconds"])}), "RECEIVER_BUSY"
    if mode == "reject":
        return JSONResponse({"code": config["code"]}, status_code=422), config["code"]
    if mode == "unauthorized-after":  # As if the grant had ended between the verification and the commit.
        raise example.Refusal("DESTINATION_UNAVAILABLE")
    if mode == "drop-before":
        return Dropped(), "DROPPED_BEFORE"
    if mode == "slow-before":  # After four seconds the example asks for the state of the grant, before the commit.
        await asyncio.sleep(config["seconds"])
    known = await db.fetchval(
        "SELECT true FROM mail_delivery WHERE organization = $1 AND caller = $2 AND delivery = $3",
        call.organization_id, call.caller_plugin_id, delivery.id)
    if not known and mode == "gone":
        raise example.Refusal("DESTINATION_GONE")
    if not known and delivery.attachments and not config["acceptsAttachments"]:
        raise example.Refusal("ATTACHMENTS_REJECTED")
    if not known and delivery.size > config["maxMessageBytes"]:
        raise example.Refusal("MESSAGE_TOO_LARGE")
    receipt = await example.receive(request.app.state.services, db, call, delivery)
    value = json.loads(data)
    # An empty part has no range that could be read.
    parts = [(name, None) for name in ("text", "html") if name in value and value[name].get("bytes") != 0]
    parts += [(item["attachmentId"], item["sha256"]) for item in delivery.attachments if item["size"]]
    await db.executemany(
        """INSERT INTO test_part (organization, caller, delivery, part, grant_id, expected)
           VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING""",
        [(call.organization_id, call.caller_plugin_id, delivery.id, name, uuid.UUID(call.grant.grant_id), expected)
         for name, expected in parts])
    if mode == "slow-after":
        await asyncio.sleep(config["seconds"])
    if mode == "drop-after":
        return Dropped(), "DROPPED_AFTER"
    return JSONResponse(receipt), receipt["disposition"]


def read_part(services: Services, grant: str, delivery: str, part: str) -> tuple[int, str]:
    """Read one part in ranges with the return direction of the grant: its size and SHA-256. Nothing else is kept."""
    digest, offset, total = hashlib.sha256(), 0, None
    while total is None or offset < total:
        answer = services.call(grant, "GET", f"/deliveries/{delivery}/parts/{part}?offset={offset}&length={RANGE}",
                               accept="application/octet-stream")
        if answer.status != 200:
            raise LookupError(str(answer.status))
        stated = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", answer.content_range or "")
        if not stated or (int(stated[1]), int(stated[2])) != (offset, offset + len(answer.body) - 1) or not answer.body:
            raise ValueError("invalid range")
        total = int(stated[3])
        digest.update(answer.body)
        offset += len(answer.body)
    return offset, digest.hexdigest()


async def read_next(db, services: Services) -> bool:
    row = await db.fetchrow(
        f"""UPDATE test_part SET attempts = attempts + 1,
               due_at = clock_timestamp() + interval '{CLAIM_SECONDS} seconds'
           WHERE (organization, caller, delivery, part) = (SELECT organization, caller, delivery, part FROM test_part
               WHERE state = 'waiting' AND due_at <= clock_timestamp() ORDER BY due_at LIMIT 1 FOR UPDATE SKIP LOCKED)
           RETURNING organization, caller, delivery, part, grant_id, attempts""")  # noqa: S608 - a constant
    if row is None:
        return False
    size = digest = None
    try:
        size, digest = await asyncio.to_thread(read_part, services, str(row["grant_id"]), str(row["delivery"]),
                                               row["part"])
        state, code = "read", None
    except ServiceError as error:
        state, code = ("failed" if isinstance(error, Refused) else "waiting"), error.code
    except LookupError as error:
        # Busy or unavailable now, which says nothing about the part.
        state, code = ("waiting" if str(error)[0] == "5" or str(error) == "429" else "failed"), "STATUS_" + str(error)
    except ValueError:
        state, code = "failed", "RANGE_ANSWER_INVALID"
    await db.execute(
        """UPDATE test_part SET state = $5, code = $6, size = $7, sha256 = $8,
               due_at = clock_timestamp() + make_interval(secs => $9)
           WHERE organization = $1 AND caller = $2 AND delivery = $3 AND part = $4""",
        row["organization"], row["caller"], row["delivery"], row["part"], state, code, size, digest,
        retry_pause(row["attempts"]))
    return True


async def work(db, services: Services) -> None:
    while True:
        try:
            if await read_next(db, services):
                continue
        except Exception as error:
            log.warning("reading a part failed: %s", type(error).__name__)
        await asyncio.sleep(1)


async def tester(request: Request) -> str:
    return (await member(request.app.state.authority, request.headers, ROUTE, PERMISSION)).organization


@guarded
async def modes(request: Request) -> Response:
    organization = await tester(request)
    return JSONResponse({name: await configured(request.app.state.db, organization, name)
                         for name in sorted(example.DESTINATIONS)})


@guarded
async def set_mode(request: Request) -> Response:
    organization, name = await tester(request), request.path_params["destination"]
    value = strict_object(await body(request), *NORMAL)
    if name not in example.DESTINATIONS:
        raise Fault("NOT_FOUND")
    numbers = ((value["seconds"], 1, 86400), (value["maxMessageBytes"], 1, NORMAL["maxMessageBytes"]),
               (0 if value["remaining"] is None else value["remaining"], 0, 1000000))
    if (value["mode"] not in MODES or value["code"] not in CODES or type(value["acceptsAttachments"]) is not bool
            or not all(type(number) is int and low <= number <= high for number, low, high in numbers)):
        raise Fault("INVALID_REQUEST")
    await request.app.state.db.execute(
        """INSERT INTO test_mode (organization, destination, config) VALUES ($1, $2, $3::jsonb)
           ON CONFLICT (organization, destination) DO UPDATE SET config = EXCLUDED.config""",
        organization, name, json.dumps(value))
    return JSONResponse(value)


def result(answer) -> dict:
    try:
        return {"status": answer.status, "body": answer.json()}
    except ValueError:
        return {"status": answer.status, "body": None}


def transmit(services: Services, grant: str, operation: str, action: str, content: dict) -> tuple[dict, str | None]:
    """One request to the mail application, and never a repeat: that is for the test to decide. The result, and for a
    new message the sender address."""
    address, step = None, "destination" if action == "send" else action
    try:
        if action == "send":
            state = result(services.call(grant, "GET", "/destination"))
            if state["status"] != 200 or not isinstance(state["body"], dict):
                return {**state, "step": step}, None
            address, step = state["body"].get("address"), action
        method, path = ACTIONS[action]
        answer = services.call(
            grant, method, path.format(operation), content_type="application/json" if method == "POST" else None,
            body=json.dumps({**content, **({"operationId": operation} if action == "send" else {})}).encode()
            if method == "POST" else b"")
        return {**result(answer), "step": step}, address
    except ServiceError as error:
        return {"class": error.kind, "code": error.code, "step": step}, address


@guarded
async def message(request: Request) -> Response:
    """Send a message through a mail application, or ask about one, cancel it or send it again. The operationId is in
    the path and the grant in the body, so a test can repeat a request exactly."""
    organization, state = await tester(request), request.app.state
    value = strict_object(await body(request, 65536), "grantId", "action", "content")
    try:
        operation, grant = uuid.UUID(request.path_params["operation"]), uuid.UUID(value["grantId"])
    except (ValueError, AttributeError, TypeError):
        raise Fault("INVALID_REQUEST") from None
    if not isinstance(value["action"], str) or value["action"] not in ACTIONS or not isinstance(value["content"], dict):
        raise Fault("INVALID_REQUEST")
    try:
        provider = (await asyncio.to_thread(state.services.grant_states, [str(grant)])).grants[0].provider
    except ServiceError as error:
        return JSONResponse({"class": error.kind, "code": error.code, "step": "grant"})
    sent, address = await asyncio.to_thread(
        transmit, state.services, str(grant), str(operation), value["action"], value["content"])
    answer = sent.get("body")
    try:
        conversation = uuid.UUID(answer["conversationId"])
    except (KeyError, TypeError, ValueError, AttributeError):
        conversation = None
    await state.db.execute(
        """INSERT INTO test_message (organization, operation, grant_id, provider, address, conversation, result)
           VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
           ON CONFLICT (organization, operation) DO UPDATE SET requests = test_message.requests + 1,
               grant_id = EXCLUDED.grant_id, provider = COALESCE(EXCLUDED.provider, test_message.provider),
               address = COALESCE(EXCLUDED.address, test_message.address),
               conversation = COALESCE(EXCLUDED.conversation, test_message.conversation), result = EXCLUDED.result""",
        organization, operation, grant, provider, address, conversation, json.dumps(sent))
    return JSONResponse(sent)


def upload(services: Services, grant: str, name: uuid.UUID, size: int, offset: int, length: int) -> tuple[dict, str]:
    """One part of an attachment, never repeated here, and the SHA-256 of the whole content. The content follows from
    the ID, so every request for the same attachment has the same bytes."""
    content = hashlib.shake_256(str(name).encode()).digest(size)
    digest = hashlib.sha256(content).hexdigest()
    try:
        answer = services.call(grant, "PUT", f"/attachments/{name}?offset={offset}&size={size}",
                               body=content[offset:offset + length], content_type="application/octet-stream")
        return result(answer), digest
    except ServiceError as error:
        return {"class": error.kind, "code": error.code}, digest


@guarded
async def attachment(request: Request) -> Response:
    """Upload one part of an attachment to the mail application. A message names the attachment afterwards."""
    organization, state = await tester(request), request.app.state
    value = strict_object(await body(request), "grantId", "size", "offset", "length")
    try:
        name, grant = uuid.UUID(request.path_params["attachment"]), uuid.UUID(value["grantId"])
    except (ValueError, AttributeError, TypeError):
        raise Fault("INVALID_REQUEST") from None
    size, offset, length = value["size"], value["offset"], value["length"]
    if (not all(type(number) is int for number in (size, offset, length)) or not 1 <= size <= MAX_ATTACHMENT
            or not 0 <= offset < size or not 1 <= length <= RANGE):
        raise Fault("INVALID_REQUEST")
    async with UPLOADS:  # Each holds the whole content.
        sent, digest = await asyncio.to_thread(upload, state.services, str(grant), name, size, offset, length)
    await state.db.execute(
        """INSERT INTO test_attachment (organization, attachment, grant_id, size, sha256, result)
           VALUES ($1, $2, $3, $4, $5, $6::jsonb)
           ON CONFLICT (organization, attachment) DO UPDATE SET requests = test_attachment.requests + 1,
               grant_id = EXCLUDED.grant_id, size = EXCLUDED.size, sha256 = EXCLUDED.sha256,
               result = EXCLUDED.result""",
        organization, name, grant, size, digest, json.dumps(sent))
    return JSONResponse({**sent, "sha256": digest})


@guarded
async def report(request: Request) -> Response:
    """Everything a test needs to prove one effect for each delivery: IDs, counts and digests, no content."""
    organization, db = await tester(request), request.app.state.db
    attempts = await db.fetch(
        """SELECT a.delivery, a.caller, a.grant_id, a.destination, a.mode, a.outcome,
                  -- Of a message that this receiver sent from the same address through the same application. The
                  -- correlation alone is a hint that a stranger can write, so the address must fit too.
                  (SELECT m.conversation FROM test_message m WHERE m.organization = a.organization
                       AND m.provider = a.caller AND m.conversation::text = lower(a.correlation)
                       AND lower(m.address) = lower(a.address) LIMIT 1) AS conversation
           FROM test_attempt a WHERE a.organization = $1 ORDER BY a.at, a.id LIMIT 5000""", organization)
    stored = await db.fetch(
        """SELECT d.delivery, d.caller, d.route, d.message, d.test, d.record, r.destination FROM mail_delivery d
           JOIN mail_record r ON r.organization = d.organization AND r.id = d.record
           WHERE d.organization = $1 ORDER BY d.stored_at, d.delivery LIMIT 5000""", organization)
    parts = await db.fetch(
        """SELECT caller, delivery, part, state, code, size, sha256, expected FROM test_part
           WHERE organization = $1 ORDER BY delivery, part LIMIT 5000""", organization)
    sent = await db.fetch(
        """SELECT operation, provider, grant_id, conversation, requests, result->>'status' AS http,
                  result->'body'->>'status' AS status, coalesce(result->>'code', result->'body'->>'code') AS code
           FROM test_message WHERE organization = $1 ORDER BY operation LIMIT 5000""", organization)
    uploads = await db.fetch(
        """SELECT attachment, grant_id, size, sha256, requests, result->>'status' AS http,
                  result->'body'->>'received' AS received,
                  coalesce(result->>'code', result->'body'->>'code') AS code
           FROM test_attachment WHERE organization = $1 ORDER BY attachment LIMIT 5000""", organization)

    def text(value: object) -> object:
        return str(value) if isinstance(value, uuid.UUID) else value
    names = {"delivery": "deliveryId", "route": "routeId", "message": "messageId", "record": "reference",
             "grant_id": "grantId", "part": "partId", "expected": "expectedSha256", "operation": "operationId",
             "conversation": "conversationId", "http": "httpStatus", "attachment": "attachmentId"}
    return JSONResponse({title: [{names.get(key, key): text(item) for key, item in row.items()} for row in rows]
                         for title, rows in (("attempts", attempts), ("deliveries", stored), ("parts", parts),
                                            ("messages", sent), ("uploads", uploads))})
