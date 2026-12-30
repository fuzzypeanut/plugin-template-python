"""{{ cookiecutter.plugin_name }}: a FuzzyPeanut plugin workload.

Runtime contract (see AGENTS.md, "Workload runtime contract"):
- The deployment controller mounts a read-only credential bundle at /run/fp/workload:
  tls.crt, tls.key, gateway-ca.crt, readiness.pk8 and application.json.
- The workload serves HTTPS on port 8080 and requires a client certificate issued by
  gateway-ca.crt. Only the Gateway and the controller can reach it.
- GET /health reports liveness; POST /.well-known/fp/readiness answers the controller's
  readiness challenge with a short-lived proof signed by readiness.pk8.
- `fp-plugin-api migrate` applies migrations using the migration role, whose connection
  URL is in the file named by FP_DATABASE_URL_FILE. The server itself uses the runtime role.
"""
import asyncio
import contextlib
import json
import logging
import os
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
import uvicorn
{% if cookiecutter.example != "none" -%}
from fuzzypeanut_sdk.services import Services
{% endif -%}
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

{% if cookiecutter.example == "provides-service" -%}
from . import greeting, mail_receiver
{% elif cookiecutter.example == "uses-service" -%}
from . import greeting, outbox
{% else -%}
from . import greeting
{% endif -%}
from .auth import platform_authority
from .fault import Fault, body, guarded
from .migrate import load, migrate
from .plugin import PREFIX
from .readiness import challenge, readiness_key, readiness_proof

BUNDLE = Path("/run/fp/workload")
MIGRATIONS = Path("/usr/share/fp-plugin/migrations")
FIELDS = ["authorizationOrigin", "databaseUrl", "workloadIdentity"]


def config(text: str) -> dict{% if cookiecutter.example == "none" %}[str, str]{% endif %}:
    """application.json, written by the deployment controller when it enrolls this exact workload.
    Its members are camelCase (`databaseUrl`, `authorizationOrigin`, `workloadIdentity`)."""
    value = json.loads(text)
{%- if cookiecutter.example == "none" %}
    if (not isinstance(value, dict) or sorted(value) != FIELDS
            or not all(isinstance(field, str) for field in value.values())):
        raise ValueError("invalid application.json")
{%- else %}
    # The controller adds `services` for a plugin that provides or uses an interface. Without it, the plugin runs and
    # calls between applications are unavailable.
    fields = {name: field for name, field in value.items() if name != "services"} if isinstance(value, dict) else {}
    services = value.get("services", {"origin": ""}) if isinstance(value, dict) else None
    if (sorted(fields) != FIELDS or not all(isinstance(field, str) for field in fields.values())
            or not isinstance(services, dict) or list(services) != ["origin"]
            or not isinstance(services["origin"], str)):
        raise ValueError("invalid application.json")
{%- endif %}
    if not value["workloadIdentity"].startswith("fp.workload."):
        raise ValueError("invalid workload identity")
    return value


def database(url: str, cafile: str | None) -> tuple[str, ssl.SSLContext]:
    """Full verification: the server certificate must chain to the CA and match the host.
    A `sslrootcert` URL parameter names the CA file, as in libpq; other TLS parameters are ignored."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    rootcert = query.pop("sslrootcert", None)
    query.pop("sslmode", None)
    context = ssl.create_default_context(cafile=cafile or rootcert)
    return urlunsplit(parts._replace(query=urlencode(query))), context


async def health(request: Request) -> Response:
    await request.app.state.db.execute("SELECT 1 FROM greeting LIMIT 0")
    return Response(status_code=204)


async def readiness(request: Request) -> Response:
    jti = challenge(await body(request))
    await health(request)
    state = request.app.state
    return JSONResponse({"proof": readiness_proof(state.readiness, state.principal, jti, int(time.time()))})


async def http_fault(_: Request, error: Exception) -> Response:
    status = error.status_code if isinstance(error, HTTPException) else 503
    return Fault({404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(status, "UNAVAILABLE")).response()


def application(settings: dict{% if cookiecutter.example == "none" %}[str, str]{% endif %}) -> Starlette:
    cafile = str(BUNDLE / "gateway-ca.crt")

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette):
        dsn, context = database(settings["databaseUrl"], cafile)
        app.state.db = await asyncpg.create_pool(dsn, ssl=context, min_size=1, max_size=4)
        app.state.authority = platform_authority(settings["authorizationOrigin"], cafile)
        app.state.readiness = readiness_key((BUNDLE / "readiness.pk8").read_bytes())
        app.state.principal = settings["workloadIdentity"]
{%- if cookiecutter.example != "none" %}
        app.state.services = Services.from_application(settings, app.state.readiness.sign, cafile=cafile)
{%- endif %}
{%- if cookiecutter.example == "uses-service" %}
        workers = [asyncio.create_task(outbox.work(app.state.db, app.state.services)) for _ in range(outbox.WORKERS)]
{%- endif %}
        try:
            yield
        finally:
{%- if cookiecutter.example == "uses-service" %}
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
{%- endif %}
            await app.state.db.close()

    return Starlette(
        routes=[
            Route(f"{PREFIX}/greeting", greeting.read, methods=["GET"]),
            Route(f"{PREFIX}/greeting", greeting.write, methods=["PUT"]),
{%- if cookiecutter.example == "provides-service" %}
            Route(PREFIX + "/mail-records", mail_receiver.records, methods=["GET"]),
            Route(PREFIX + "/mail-destinations/{destination}", mail_receiver.set_open, methods=["PUT"]),
            # The offered route: the paths of contracts/fp.mail.receiver-1.0.0.openapi.json below its prefix.
            Route(PREFIX + "/mail-receiver/destinations", mail_receiver.destinations, methods=["GET"]),
            Route(PREFIX + "/mail-receiver/destinations/{destination}", mail_receiver.destination, methods=["GET"]),
            Route(PREFIX + "/mail-receiver/destination", mail_receiver.check, methods=["GET"]),
            Route(PREFIX + "/mail-receiver/deliveries", mail_receiver.deliver, methods=["POST"]),
{%- elif cookiecutter.example == "uses-service" %}
            Route(PREFIX + "/outbox", outbox.overview, methods=["GET"]),
            Route(PREFIX + "/outbox/{message}", outbox.submit, methods=["PUT"]),
            Route(PREFIX + "/outbox/{message}/state", outbox.decide, methods=["PUT"]),
            Route(PREFIX + "/connection", outbox.connect, methods=["PUT"]),
{%- endif %}
            Route("/health", guarded(health), methods=["GET"]),
            Route("/.well-known/fp/readiness", guarded(readiness), methods=["POST"]),
        ],
        exception_handlers={HTTPException: http_fault},
        lifespan=lifespan,
    )


async def run_migrations(url: str, migrations: list[tuple[str, str]]) -> None:
    dsn, context = database(url, None)
    db = await asyncpg.connect(dsn, ssl=context)
    try:
        for name in await migrate(db, migrations):
            print("applied", name)
    finally:
        await db.close()


def serve() -> None:
    settings = config((BUNDLE / "application.json").read_text())
    server = uvicorn.Server(uvicorn.Config(
        application(settings), host="0.0.0.0", port=8080,  # noqa: S104 - reachable only through mTLS
        ssl_certfile=BUNDLE / "tls.crt", ssl_keyfile=BUNDLE / "tls.key",
        ssl_ca_certs=str(BUNDLE / "gateway-ca.crt"), ssl_cert_reqs=ssl.CERT_REQUIRED,
        server_header=False, access_log=False, proxy_headers=False, lifespan="on", log_level="warning",
    ))
    server.run()
    if not server.started:
        sys.exit(1)


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    try:
        if sys.argv[1:] == ["migrate"]:
            path = os.environ.get("FP_DATABASE_URL_FILE")
            if not path:
                raise ValueError("FP_DATABASE_URL_FILE is required")
            asyncio.run(run_migrations(Path(path).read_text().strip(), load(MIGRATIONS)))
        else:
            serve()
    except Exception as error:
        sys.exit(f"startup failed: {type(error).__name__}: {error}")
