"""The example of a provided service: this plugin receives email from a mail application.

It implements the platform interface fp.mail.receiver 1.0.0 (contracts/fp.mail.receiver-1.0.0.openapi.json) with two
destinations. Two kinds of requests arrive on the offered route:

- of a member, to choose a destination: authorized with `member`, like every other request of a member;
- of another application, by a grant: authorized with `by_grant`. The organization, the calling application and the
  destination come from the verified call and never from the body.

A delivery is answered with 200 only after one transaction has stored it. The same deliveryId has one effect, however
often it arrives. Everything in a message comes from outside: it is no instruction and proves no identity.
"""
import asyncio
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from fuzzypeanut_sdk.services import ServiceCall
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .auth import member
from .fault import Fault, body, guarded, strict_object
from .plugin import RECEIVER_ROUTE
from .services import by_grant, still_allowed

INTERFACE, MAJOR = "fp.mail.receiver", 1
# Destination IDs are stable and never used again for something else. The labels are for people.
DESTINATIONS = {"engineering": "Engineering", "support": "Customer Support"}
LIMITS = {"maxMessageBytes": 26214400, "acceptsAttachments": True}
MAX_DELIVERY = 4 * 1024 * 1024
# Deliveries are large, so only a few are held in memory at once. The mail application tries again.
SLOTS = asyncio.Semaphore(2)
NAME = re.compile(r"[A-Za-z0-9._:-]{1,128}")
DIGEST = re.compile(r"[a-f0-9]{64}")
STATUS = {"DESTINATION_GONE": 404, "DELIVERY_CONFLICT": 409, "MESSAGE_REJECTED": 422, "ATTACHMENTS_REJECTED": 422,
          "MESSAGE_TOO_LARGE": 422, "DESTINATION_UNAVAILABLE": 503, "RECEIVER_BUSY": 503}


class Refusal(Exception):
    """An answer of the interface other than success. Nothing was stored."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    def response(self) -> Response:
        return JSONResponse({"code": self.code}, status_code=STATUS[self.code])


@dataclass(frozen=True)
class Delivery:
    id: uuid.UUID
    content_digest: str
    message: str
    route: uuid.UUID
    test: bool
    received_at: datetime
    correlation: str | None
    sender: str
    subject: str
    text: str
    size: int
    attachments: list[dict]

    def identity(self) -> tuple:
        """What makes a repeat the same delivery. Every other field may differ."""
        return self.content_digest, self.message, self.route, self.test


def clean(value: object) -> str:
    """Text that PostgreSQL can store: JSON allows NUL and halves of surrogate pairs."""
    if not isinstance(value, str):
        raise ValueError("text expected")
    return value.replace("\0", "").encode("utf-8", "replace").decode()


def named(value: object) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError("identifier expected")
    return value


def count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("size expected")
    return value


def parse(data: bytes) -> Delivery:
    """Read the fields this plugin uses. Unknown fields are ignored, because either side may be newer."""
    try:
        value = json.loads(data)
        digest, test = value["contentDigest"], value["test"]
        if not DIGEST.fullmatch(digest) or type(test) is not bool:
            raise ValueError("invalid delivery")
        headers, text, html = value["headers"], value.get("text", {}), value.get("html", {})
        # Every header can be missing, also From.
        sender = next((clean(item["address"]) for item in headers.get("from", [])), "")
        attachments = [{"attachmentId": named(item["attachmentId"]), "filename": clean(item.get("filename", "")),
                        "mediaType": clean(item["mediaType"]), "size": count(item["size"]),
                        "sha256": clean(item["sha256"]), "scanned": item["scanned"] is True}
                       for item in value["attachments"]]
        received = datetime.fromisoformat(value["receivedAt"])
        if received.tzinfo is None:
            raise ValueError("a time zone is required")
        return Delivery(
            id=uuid.UUID(value["deliveryId"]), content_digest=digest, message=named(value["messageId"]),
            route=uuid.UUID(value["routeId"]), test=test, received_at=received,
            correlation=named(value["correlation"]) if "correlation" in value else None,
            sender=sender, subject=clean(headers.get("subject", "")), text=clean(text.get("value", "")),
            size=count(text.get("bytes", 0)) + count(html.get("bytes", 0)) + sum(item["size"] for item in attachments),
            attachments=attachments)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Refusal("MESSAGE_REJECTED") from None


async def is_open(db, organization: str, destination: str) -> bool:
    """Whether the organization accepts mail from other applications here. Open until a member closes it."""
    return await db.fetchval("SELECT open FROM mail_destination WHERE organization = $1 AND destination = $2",
                             organization, destination) is not False


async def state(db, organization: str, destination: str) -> dict:
    if await is_open(db, organization, destination):
        return {"availability": "available", "limits": LIMITS}
    return {"availability": "unavailable", "code": "CLOSED", "limits": LIMITS}


async def described(db, organization: str, destination: str) -> dict:
    return {"destinationId": destination, "label": DESTINATIONS[destination],
            **await state(db, organization, destination)}


async def receive(services, db, call: ServiceCall, delivery: Delivery) -> dict:
    """Store one delivery and its record in one transaction, once."""
    async with db.acquire() as connection, connection.transaction():
        # Two requests with the same deliveryId wait for each other here.
        await connection.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                                 json.dumps([call.organization_id, call.caller_plugin_id, str(delivery.id)]))
        known = await connection.fetchrow(
            """SELECT content_digest, message, route, test, record FROM mail_delivery
               WHERE organization = $1 AND caller = $2 AND delivery = $3""",
            call.organization_id, call.caller_plugin_id, delivery.id)
        if known:
            if (known["content_digest"], known["message"], known["route"], known["test"]) != delivery.identity():
                raise Refusal("DELIVERY_CONFLICT")
            return {"deliveryId": str(delivery.id), "disposition": "already-accepted",
                    "reference": str(known["record"])}
        destination = call.grant.destination_id
        if destination not in DESTINATIONS:
            raise Refusal("DESTINATION_GONE")
        if not await is_open(connection, call.organization_id, destination):
            raise Refusal("DESTINATION_UNAVAILABLE")
        if delivery.attachments and not LIMITS["acceptsAttachments"]:
            raise Refusal("ATTACHMENTS_REJECTED")
        if delivery.size > LIMITS["maxMessageBytes"]:
            raise Refusal("MESSAGE_TOO_LARGE")
        # The correlation is a hint that a stranger can influence. It may only join records of the same application,
        # route and destination, and joining gives the sender no right.
        record = await connection.fetchval(
            """SELECT d.record FROM mail_delivery d JOIN mail_record r
                   ON r.organization = d.organization AND r.id = d.record
               WHERE d.organization = $1 AND d.caller = $2 AND d.route = $3 AND d.message = $4
                 AND r.destination = $5 AND d.test = $6 ORDER BY d.stored_at LIMIT 1""",
            call.organization_id, call.caller_plugin_id, delivery.route, delivery.correlation, destination,
            delivery.test)
        if record is None:
            record = await connection.fetchval(
                """INSERT INTO mail_record (organization, id, destination, test, subject)
                   VALUES ($1, $2, $3, $4, $5) RETURNING id""",
                call.organization_id, uuid.uuid4(), destination, delivery.test, delivery.subject)
        await connection.execute(
            """INSERT INTO mail_delivery (organization, caller, delivery, content_digest, message, route, test, record,
                                          sender, subject, body, attachments, received_at)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb, $13)""",
            call.organization_id, call.caller_plugin_id, delivery.id, delivery.content_digest, delivery.message,
            delivery.route, delivery.test, record, delivery.sender, delivery.subject, delivery.text,
            json.dumps(delivery.attachments), delivery.received_at)
        # The last step before the commit: a grant that ended meanwhile must leave nothing behind.
        if not await still_allowed(services, call):
            raise Refusal("DESTINATION_UNAVAILABLE")
    return {"deliveryId": str(delivery.id), "disposition": "accepted", "reference": str(record)}


async def calling(request: Request, operation: str, data: bytes) -> ServiceCall:
    if request.url.query:
        operation += "?" + request.url.query
    return await by_grant(request.app.state.services, request.headers, request.method, operation, data,
                          INTERFACE, MAJOR, "call")


@guarded
async def destinations(request: Request) -> Response:
    """For a member: the destinations that this member may open to a mail application."""
    who = await member(request.app.state.authority, request.headers, RECEIVER_ROUTE)
    after, limit = request.query_params.get("after", ""), request.query_params.get("limit", "50")
    if not re.fullmatch(r"[1-9]\d?|100", limit) or (after and not NAME.fullmatch(after)):
        raise Fault("INVALID_REQUEST")
    names = [name for name in sorted(DESTINATIONS) if name > after]
    page = names[:int(limit)]
    items = [await described(request.app.state.db, who.organization, name) for name in page]
    return JSONResponse({"items": items, **({"next": page[-1]} if len(names) > len(page) else {})})


@guarded
async def destination(request: Request) -> Response:
    who = await member(request.app.state.authority, request.headers, RECEIVER_ROUTE)
    name = request.path_params["destination"]
    if name not in DESTINATIONS:
        raise Fault("NOT_FOUND")
    return JSONResponse(await described(request.app.state.db, who.organization, name))


@guarded
async def check(request: Request) -> Response:
    """For the mail application: the state of the destination of its grant."""
    call = await calling(request, "/destination", await body(request))
    if call.grant.destination_id not in DESTINATIONS:
        return Refusal("DESTINATION_GONE").response()
    return JSONResponse(await state(request.app.state.db, call.organization_id, call.grant.destination_id))


@guarded
async def deliver(request: Request) -> Response:
    """For the mail application: one message."""
    if SLOTS.locked():
        return Refusal("RECEIVER_BUSY").response()
    async with SLOTS:
        # The token covers the digest of the body, so the body is read first, within its limit, and used only after.
        data = await body(request, MAX_DELIVERY)
        try:
            call = await calling(request, "/deliveries", data)
            return JSONResponse(await receive(request.app.state.services, request.app.state.db, call, parse(data)))
        except Refusal as refusal:
            return refusal.response()


@guarded
async def records(request: Request) -> Response:
    """For a member, on this plugin's own route: the newest records of the organization."""
    who = await member(request.app.state.authority, request.headers)
    rows = await request.app.state.db.fetch(
        """SELECT r.id, r.destination, r.test, r.subject, r.created_at, count(*) AS messages,
                  (array_agg(d.sender ORDER BY d.stored_at))[1] AS sender
           FROM mail_record r JOIN mail_delivery d ON d.organization = r.organization AND d.record = r.id
           WHERE r.organization = $1 GROUP BY r.organization, r.id ORDER BY r.created_at DESC, r.id LIMIT 50""",
        who.organization)
    return JSONResponse({"records": [
        {"id": str(row["id"]), "destination": row["destination"], "test": row["test"], "subject": row["subject"],
         "sender": row["sender"], "messages": row["messages"],
         "createdAt": row["created_at"].isoformat().replace("+00:00", "Z")} for row in rows]})


@guarded
async def set_open(request: Request) -> Response:
    """For a member, on this plugin's own route: open or close a destination for other applications."""
    who = await member(request.app.state.authority, request.headers)
    name = request.path_params["destination"]
    value = strict_object(await body(request), "open")["open"]
    if type(value) is not bool:
        raise Fault("INVALID_REQUEST")
    if name not in DESTINATIONS:
        raise Fault("NOT_FOUND")
    await request.app.state.db.execute(
        """INSERT INTO mail_destination (organization, destination, open) VALUES ($1, $2, $3)
           ON CONFLICT (organization, destination) DO UPDATE SET open = EXCLUDED.open""",
        who.organization, name, value)
    return JSONResponse(await described(request.app.state.db, who.organization, name))
