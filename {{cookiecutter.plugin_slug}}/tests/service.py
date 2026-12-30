"""Service test: drives the real plugin image over mutual TLS, as the Gateway and controller do.

Run by tests/run.sh inside the pinned Python container. Every check prints PASS or raises.
Tokens here are TEST FIXTURES understood only by tests/fixtures/authorization.py.
"""
import base64
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import uuid

PREFIX = "/api/v1/plugins/" + os.environ["FP_PLUGIN_ID"]
FIXTURES = Path("/fixtures")
# Fixed synthetic members, so separate invocations (before and after a restart) act for the same people.
ALICE, BOB = "6f1c2b9e-0d4a-4c1e-9a57-3b8e2d7f4a10", "a4e9d3c2-7b1f-4e8a-b6d5-1c0f9e8a7b21"


def token(subject, organization, decision="allow", route="api"):
    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    return f"{part({'alg': 'EdDSA'})}.{part({'sub': subject, 'organization_id': organization, 'fixture': decision, 'fixture_route': route})}.fixture"


def context(client_certificate=True):
    tls = ssl.create_default_context(cafile=FIXTURES / "ca.crt")
    if client_certificate:
        tls.load_cert_chain(FIXTURES / "client.crt", FIXTURES / "client.key")
    return tls


def call(method, path, *, auth=None, body=None, headers=None, raw=None):
    connection = http.client.HTTPSConnection("plugin", 8080, context=context(), timeout=10)
    sent = dict(headers or {})
    if auth:
        sent["Authorization"] = "Bearer " + auth
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        sent.setdefault("Content-Type", "application/json")
    connection.request(method, path, body=data, headers=sent)
    response = connection.getresponse()
    payload = response.read()
    connection.close()
    return response.status, (json.loads(payload) if payload else None)


def expect(label, actual, wanted):
    if actual != wanted:
        raise AssertionError(f"{label}: expected {wanted!r}, got {actual!r}")
    print("PASS", label)


def wait():
    for _ in range(60):
        try:
            if call("GET", "/health")[0] == 204:
                return
        except OSError:
            pass
        time.sleep(1)
    raise AssertionError("plugin did not become healthy")


def transport():
    wait()
    expect("liveness over mTLS", call("GET", "/health")[0], 204)
    try:
        with socket.create_connection(("plugin", 8080), timeout=5) as raw:
            with context(client_certificate=False).wrap_socket(raw, server_hostname="plugin") as tls:
                tls.sendall(b"GET /health HTTP/1.1\r\nHost: plugin\r\n\r\n")
                if tls.recv(1):
                    raise AssertionError("plugin answered a client without a certificate")
    except (ssl.SSLError, ConnectionResetError, BrokenPipeError):
        pass
    print("PASS clients without a gateway-issued certificate are refused")


def readiness():
    challenge = str(uuid.uuid4())
    status, body = call("POST", "/.well-known/fp/readiness", body={"challenge": challenge})
    expect("readiness answers a challenge", status, 200)
    message, signature = body["proof"].rsplit(".", 1)
    claims = json.loads(base64.urlsafe_b64decode(message.split(".")[1] + "=="))
    identity = (FIXTURES / "workload-identity").read_text().strip()
    expect("readiness proof claims", (claims["jti"], claims["iss"], claims["sub"], claims["aud"], claims["scope"],
                                      claims["exp"] - claims["iat"]),
           (challenge, identity, identity, "fp.identity", "identity:workload-readiness", 5))
    with tempfile.TemporaryDirectory() as work:
        Path(work, "message").write_text(message)
        Path(work, "signature").write_bytes(base64.urlsafe_b64decode(signature + "=="))
        subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", FIXTURES / "readiness.pub",
                        "-in", Path(work, "message"), "-sigfile", Path(work, "signature")], check=True, capture_output=True)
    print("PASS readiness proof is signed by the provisioned readiness key")


def authorization():
    path = PREFIX + "/greeting"
    expect("missing delegation is 401", call("GET", path)[0], 401)
    expect("cookies are refused", call("GET", path, auth=token(ALICE, "org-a"), headers={"Cookie": "s=1"})[0], 401)
    expect("denied delegation is 403", call("GET", path, auth=token(ALICE, "org-a", "deny"))[0], 403)
    expect("unavailable authority fails closed", call("GET", path, auth=token(ALICE, "org-a", "unavailable"))[0], 503)
    expect("unauthorized writes are refused before validation",
           call("PUT", path, auth=token(ALICE, "org-a", "deny"), raw=b"not json")[0], 403)


def greeting():
    path = PREFIX + "/greeting"
    alice = token(ALICE, "org-a")
    status, body = call("GET", path, auth=alice)
    expect("default greeting", (status, body["message"], body["revision"], body["updatedAt"]),
           (200, "Hello, world!", 0, None))
    status, body = call("PUT", path, auth=alice, body={"message": "  Hi from Alice  "})
    expect("write greeting", (status, body["message"], body["revision"]), (200, "Hi from Alice", 1))
    expect("read back", call("GET", path, auth=alice)[1]["message"], "Hi from Alice")
    expect("second write increments revision", call("PUT", path, auth=alice, body={"message": "Hi again"})[1]["revision"], 2)
    expect("another member sees only their own", call("GET", path, auth=token(BOB, "org-a"))[1]["message"], "Hello, world!")
    expect("the same member in another organization is separate",
           call("GET", path, auth=token(ALICE, "org-b"))[1]["message"], "Hello, world!")
    for label, kwargs in [("empty greeting", {"body": {"message": "   "}}),
                          ("too long greeting", {"body": {"message": "x" * 201}}),
                          ("control characters", {"body": {"message": "a\nb"}}),
                          ("unknown fields", {"body": {"message": "ok", "extra": 1}}),
                          ("non-JSON body", {"raw": b"message=hi", "headers": {"Content-Type": "text/plain"}})]:
        expect(f"{label} is 400", call("PUT", path, auth=alice, **kwargs)[0], 400)


def persisted():
    wait()
    expect("greeting survives a restart", call("GET", PREFIX + "/greeting", auth=token(ALICE, "org-a"))[1]["message"],
           "Hi again")


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
