"""The example feature: each member keeps one greeting per organization.
Replace it with your own; keep the shape: authorize first, then scope every query
to the member's organization (and user, for personal data)."""
import unicodedata

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .auth import member
from .fault import Fault, body, guarded, strict_object

DEFAULT = "Hello, world!"
MAX_CHARS = 200


def validate(message: object) -> str:
    """Trim and validate a greeting: 1 to 200 characters, no control characters."""
    if not isinstance(message, str):
        raise Fault("INVALID_REQUEST")
    message = message.strip()
    if not 0 < len(message) <= MAX_CHARS or any(unicodedata.category(c) == "Cc" for c in message):
        raise Fault("INVALID_REQUEST")
    return message


def update(content_type: str | None, data: bytes) -> str:
    """Parse `{"message": string}` and nothing else."""
    if (content_type or "").split(";")[0].strip() != "application/json":
        raise Fault("INVALID_REQUEST")
    return validate(strict_object(data, "message")["message"])


def greeting(row) -> Response:
    if row is None:
        return JSONResponse({"message": DEFAULT, "revision": 0, "updatedAt": None})
    return JSONResponse({"message": row["message"], "revision": row["revision"],
                         "updatedAt": row["updated_at"].isoformat().replace("+00:00", "Z")})


@guarded
async def read(request: Request) -> Response:
    state = request.app.state
    who = await member(state.authority, request.headers)
    row = await state.db.fetchrow(
        "SELECT message, revision, updated_at FROM greeting WHERE organization = $1 AND subject = $2",
        who.organization, who.subject)
    return greeting(row)


@guarded
async def write(request: Request) -> Response:
    state = request.app.state
    # Authorize before reading the body, so unauthenticated callers learn nothing from validation errors.
    who = await member(state.authority, request.headers)
    message = update(request.headers.get("content-type"), await body(request))
    row = await state.db.fetchrow(
        """INSERT INTO greeting (organization, subject, message) VALUES ($1, $2, $3)
           ON CONFLICT (organization, subject) DO UPDATE
               SET message = EXCLUDED.message, revision = greeting.revision + 1, updated_at = clock_timestamp()
           RETURNING message, revision, updated_at""",
        who.organization, who.subject, message)
    return greeting(row)
