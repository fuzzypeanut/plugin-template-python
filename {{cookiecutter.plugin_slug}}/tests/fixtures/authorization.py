"""TEST FIXTURE ONLY: a stand-in for the platform Authorization service.

It implements POST /api/v1/authorization/check from the Authorization contract, but it does not
verify signatures. Each test token carries a "fixture" claim (allow, deny or unavailable) that picks
the answer. It also asserts the plugin asked the right question: the action, organization and route
resource must match what the plugin manifest registers. A wrong question is answered 403, so the
service test fails if the plugin checks the wrong permission or resource.
Production plugins always talk to the real Authorization service.
"""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl

PLUGIN = os.environ["FIXTURE_PLUGIN_ID"]
EXPECTED_ACTION = PLUGIN + ".use"


def claims(header: str) -> dict:
    token = header.removeprefix("Bearer ")
    body = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/api/v1/authorization/check":
            return self.answer(404, {"code": "NOT_FOUND"})
        try:
            token = claims(self.headers["Authorization"])
            check = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        except (KeyError, ValueError, IndexError, TypeError):
            return self.answer(401, {"code": "UNAUTHENTICATED"})
        resource = check.get("resource", {})
        right_question = (
            check.get("action") == EXPECTED_ACTION
            and check.get("organizationId") == token.get("organization_id") == resource.get("organizationId")
            and resource.get("owner") == PLUGIN and resource.get("type") == "platform.route"
            and resource.get("id") == "api" and resource.get("capabilityVersion") == "1.0.0"
        )
        if not right_question:
            print("FIXTURE wrong authorization question:", json.dumps(check), flush=True)
            return self.answer(403, {"code": "FORBIDDEN"})
        decision = token.get("fixture")
        if decision == "unavailable":
            return self.answer(503, {"code": "UNAVAILABLE"})
        self.answer(200, {"decision": "allow" if decision == "allow" else "deny", "policyRevision": 1,
                          "validUntil": "2099-01-01T00:00:00Z"})

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("0.0.0.0", 8443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("/fixtures/authorization.crt", "/fixtures/authorization.key")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
