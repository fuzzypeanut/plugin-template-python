"""TEST FIXTURE ONLY: a stand-in for the platform.

As Authorization, it implements POST /api/v1/authorization/check from the Authorization contract, but it does not
verify the signature of a member's delegation. Each test token carries a "fixture" claim (allow, deny or unavailable)
that picks the answer. It also asserts the plugin asked the right question: the action, organization and route
resource must match what the plugin manifest registers. A wrong question is answered 403, so the
service test fails if the plugin checks the wrong permission or resource.

With FIXTURE_SERVICES=1 it also stands in for calls between applications (contracts/services/v1.md): the verification
of a call at Authorization, and on port 8445 the private endpoint of the Gateway with providers, the state of grants
and calls by grant. Here it does verify the plugin's own proofs: signature, claims, digests and single use. The tests
choose the answers through /fixture/. A wrong question is refused and named in the log.

It proves that the plugin asks correctly, not that the platform answers so. Production plugins always talk to the
real services.
"""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import time

PLUGIN = os.environ["FIXTURE_PLUGIN_ID"]
# Each route ID of plugin.json with the last part of its permission.
ROUTES = dict(pair.split(":") for pair in os.environ.get("FIXTURE_ROUTES", "api:use").split(","))
SERVICES = os.environ.get("FIXTURE_SERVICES") == "1"
GRANT_CALL = re.compile(r"/internal/v1/services/grants/([0-9a-f-]{36})(/.+)")
# The operations of fp.mail.receiver that its contract marks with x-fp-service-call: call.
CALLABLE = {("GET", "/destination"), ("POST", "/deliveries")}
# The return operation, which the provider calls at the mail application.
PART = re.compile(r"/deliveries/([0-9a-f-]{36})/parts/([A-Za-z0-9._:-]{1,128})\?offset=(\d+)&length=(\d+)")
lock = threading.Lock()
used, tokens, requests, received = set(), {}, [], set()
script = {"providers": [], "grants": {}, "applicationActive": True, "answers": [], "parts": {}}


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def digest(data: bytes) -> str:
    return b64(hashlib.sha256(data).digest())


def claims(header: str) -> dict:
    return json.loads(unb64(header.removeprefix("Bearer ").split(".")[1]))


def signed(header: str) -> bool:
    message, signature = header.removeprefix("Bearer ").rsplit(".", 1)
    with tempfile.TemporaryDirectory() as work:
        Path(work, "message").write_text(message)
        Path(work, "signature").write_bytes(unb64(signature))
        return subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", "/fixtures/readiness.pub",
                               "-in", Path(work, "message"), "-sigfile", Path(work, "signature")],
                              capture_output=True).returncode == 0


def proof_problem(header: str, scope: str, command: str) -> str | None:
    """What is wrong with the plugin's own proof, or None. A proof is good once."""
    try:
        value, head = claims(header), json.loads(unb64(header.removeprefix("Bearer ").split(".")[0]))
        identity = Path("/fixtures/workload-identity").read_text().strip()
        now = time.time()
        if head.get("alg") != "EdDSA" or "kid" in head:
            return "algorithm"
        if (value["iss"], value["sub"], value["aud"], value["scope"]) != (identity, identity, "fp.authorization", scope):
            return "issuer, audience or scope"
        if not (value["iat"] == value["nbf"] <= now + 1 and now < value["exp"] <= value["iat"] + 5):
            return "time"
        if value["command_digest"] != command:
            return "command digest"
        if not signed(header):
            return "signature"
        with lock:
            if value["jti"] in used:
                return "replay"
            used.add(value["jti"])
    except (KeyError, ValueError, IndexError, TypeError):
        return "form"
    return None


class Handler(BaseHTTPRequestHandler):
    def read(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_GET(self):
        if SERVICES and self.path == "/fixture/requests":
            with lock:
                return self.answer(200, {"requests": requests})
        self.answer(404, {"code": "NOT_FOUND"})

    def do_POST(self):
        if self.path == "/api/v1/authorization/check":
            return self.check()
        if SERVICES and self.path == "/api/v1/authorization/service-calls/verify":
            return self.verify()
        if SERVICES and self.path == "/fixture/tokens":
            value = json.loads(self.read())
            with lock:
                tokens[value.pop("token")] = value
            return self.answer(200, {})
        if SERVICES and self.path == "/fixture/script":
            with lock:
                script.update(json.loads(self.read()))
            return self.answer(200, {})
        self.answer(404, {"code": "NOT_FOUND"})

    def check(self):
        try:
            token = claims(self.headers["Authorization"])
            check = json.loads(self.read())
        except (KeyError, ValueError, IndexError, TypeError, AttributeError):
            return self.answer(401, {"code": "UNAUTHENTICATED"})
        resource = check.get("resource", {})
        # A token names the route it was issued for, as a delegation does. Without one it is the route "api".
        route = token.get("fixture_route", "api")
        right_question = (
            route in ROUTES and check.get("action") == f"{PLUGIN}.{ROUTES[route]}"
            and check.get("organizationId") == token.get("organization_id") == resource.get("organizationId")
            and resource.get("owner") == PLUGIN and resource.get("type") == "platform.route"
            and resource.get("id") == route and resource.get("capabilityVersion") == "1.0.0"
        )
        if not right_question:
            print("FIXTURE wrong authorization question:", json.dumps(check), flush=True)
            return self.answer(403, {"code": "FORBIDDEN"})
        decision = token.get("fixture")
        if decision == "unavailable":
            return self.answer(503, {"code": "UNAVAILABLE"})
        self.answer(200, {"decision": "allow" if decision == "allow" else "deny", "policyRevision": 1,
                          "validUntil": "2099-01-01T00:00:00Z"})

    def verify(self):
        data = self.read()
        problem = proof_problem(self.headers.get("Authorization", ""), "authorization:service-check", digest(data))
        if problem:
            print("FIXTURE wrong proof of the provider:", problem, flush=True)
            return self.answer(401, {"code": "UNAUTHENTICATED"})
        asked = json.loads(data)
        with lock:
            issued = tokens.pop(asked.get("token"), None)
        if issued and issued.get("unavailable"):
            return self.answer(503, {"code": "UNAVAILABLE"})
        if issued is None or asked != {"token": asked["token"], **issued["request"]}:
            print("FIXTURE refused a verification of", asked.get("method"), asked.get("operation"), flush=True)
            return self.answer(403, {"code": "FORBIDDEN"})
        self.answer(200, issued["call"])

    def answer(self, status, body, headers=None):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class PrivateGateway(Handler):
    """The private listener: only /internal/v1/services/ exists here."""

    def failure(self, status, kind, code):
        self.answer(status, {"class": kind, "code": code}, {"X-FP-Service-Result": "platform"})

    def do_GET(self):
        self.call(b"")

    def do_POST(self):
        self.call(self.read())

    def call(self, data):
        stated = self.headers.get("X-FP-Content-Digest", "")
        text = "\n".join(("fp.service-call.v1", self.command, self.path, stated, "",
                          self.headers.get("X-FP-Parent-Call", "")))
        problem = proof_problem(self.headers.get("Authorization", ""), "authorization:service-call",
                                digest(text.encode()))
        if problem or stated != digest(data) or "X-FP-Delegation" in self.headers:
            print("FIXTURE wrong proof of the caller:", problem or "content digest or delegation", flush=True)
            return self.failure(401, "retry", "PROOF_INVALID")
        with lock:
            now = json.loads(json.dumps(script))
        platform = {"X-FP-Service-Result": "platform"}
        if (self.command, self.path) == ("POST", "/internal/v1/services/providers"):
            if json.loads(data) != {"interface": "fp.mail.receiver", "major": 1}:
                print("FIXTURE wrong question for providers", flush=True)
                return self.failure(403, "refused", "CALL_DENIED")
            return self.answer(200, {"providers": now["providers"]}, platform)
        if (self.command, self.path) == ("POST", "/internal/v1/services/grants/state"):
            states = [{"grantId": grant, **now["grants"].get(grant, {"state": "unknown", "reason": "GRANT_UNKNOWN"})}
                      for grant in json.loads(data)["grantIds"]]
            return self.answer(200, {"applicationActive": now["applicationActive"], "grants": states}, platform)
        target = GRANT_CALL.fullmatch(self.path)
        part = PART.fullmatch(target[2]) if target and self.command == "GET" else None
        if not target or not (part or (self.command, target[2]) in CALLABLE):
            print("FIXTURE unknown operation:", self.command, self.path, flush=True)
            return self.failure(403, "refused", "OPERATION_UNKNOWN")
        grant = now["grants"].get(target[1], {"state": "unknown", "reason": "GRANT_UNKNOWN"})
        if grant["state"] != "valid":
            kind = "unavailable" if grant["state"] == "paused" else "refused"
            return self.failure(503 if kind == "unavailable" else 403, kind, grant["reason"])
        if part:
            with lock:
                answer = script["answers"].pop(0) if script["answers"] else None
            if answer:
                return self.answer(answer["status"], answer.get("body", {}), {"X-FP-Service-Result": "provider"})
            return self.part(now["parts"].get(part[2]), int(part[3]), int(part[4]))
        body = json.loads(data) if data else {}
        with lock:
            requests.append({"grantId": target[1], "operation": target[2], "body": body})
            answer = script["answers"].pop(0) if script["answers"] else {}
            known = body.get("deliveryId") in received
            if answer.get("status", 200) == 200:
                received.add(body.get("deliveryId"))
        if answer.get("drop"):  # Stored, and the answer is lost.
            self.close_connection = True
            return self.connection.shutdown(socket.SHUT_RDWR)
        self.answer(answer.get("status", 200), answer.get("body", {
            "deliveryId": body.get("deliveryId"), "disposition": "already-accepted" if known else "accepted"}),
            {"X-FP-Service-Result": "provider"})


    def part(self, text, offset, length):
        """A range of a part of a delivery: tests give the parts as text."""
        content = (text or "").encode()
        if text is None or not 1 <= length <= 2097152 or offset >= len(content):
            code = "PART_UNKNOWN" if text is None else "RANGE_INVALID"
            return self.answer(404 if text is None else 416, {"code": code}, {"X-FP-Service-Result": "provider"})
        data = content[offset:offset + length]
        self.send_response(200)
        for name, value in (("Content-Type", "application/octet-stream"), ("Content-Length", str(len(data))),
                            ("Content-Range", f"bytes {offset}-{offset + len(data) - 1}/{len(content)}"),
                            ("X-FP-Service-Result", "provider")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)


def listen(port, handler, name):
    server = ThreadingHTTPServer(("0.0.0.0", port), handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(f"/fixtures/{name}.crt", f"/fixtures/{name}.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    return server


if SERVICES:
    threading.Thread(target=listen(8445, PrivateGateway, "gateway").serve_forever, daemon=True).start()
listen(8443, Handler, "authorization").serve_forever()
