"""Every failure maps to one status and a stable code. Never put internal detail in a response."""
import functools
import json
import logging
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

STATUS = {
    "INVALID_REQUEST": 400,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "PAYLOAD_TOO_LARGE": 413,
    "UNAVAILABLE": 503,
}
MAX_BODY = 16 * 1024
log = logging.getLogger("fp_plugin_api")


class Fault(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

    def response(self) -> Response:
        return JSONResponse({"code": self.code}, status_code=STATUS[self.code])


def guarded(handler: Callable[[Request], Awaitable[Response]]) -> Callable[[Request], Awaitable[Response]]:
    """Known faults become their response; anything else becomes UNAVAILABLE, logged without detail."""
    @functools.wraps(handler)
    async def run(request: Request) -> Response:
        try:
            return await handler(request)
        except Fault as fault:
            return fault.response()
        except Exception as error:
            log.warning("request failed: %s", type(error).__name__)
            return Fault("UNAVAILABLE").response()
    return run


async def body(request: Request, limit: int = MAX_BODY) -> bytes:
    """Read at most `limit` bytes of request body."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise Fault("PAYLOAD_TOO_LARGE")
    return bytes(data)


def strict_object(data: bytes, *fields: str) -> dict[str, object]:
    """Parse a JSON object with exactly these fields; duplicate or unknown fields are invalid."""
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate field")
        return result
    try:
        value = json.loads(data, object_pairs_hook=unique)
    except (ValueError, UnicodeDecodeError):
        raise Fault("INVALID_REQUEST") from None
    if not isinstance(value, dict) or sorted(value) != sorted(fields):
        raise Fault("INVALID_REQUEST")
    return value
