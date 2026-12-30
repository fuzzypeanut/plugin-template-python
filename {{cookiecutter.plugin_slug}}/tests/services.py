"""Service test for calls between applications, driven like tests/service.py.

The platform is the stand-in in tests/fixtures/authorization.py: it verifies this plugin's proofs, refuses wrong
questions, and answers as each case chooses.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import secrets
import sys
import time
import uuid

from service import ALICE, PREFIX, call, context, expect, token, wait

CALLER, PROVIDER = "org.example.mail", "org.example.tracker"
ROUTE = "3b0c6f0e-6f0f-4a55-9a43-0d6b5f1f3a10"


def platform(method, path, body=None):
    connection = http.client.HTTPSConnection("authorization", 8443, context=context(), timeout=10)
    connection.request(method, path, body=None if body is None else json.dumps(body))
    response = connection.getresponse()
    value = json.loads(response.read())
    connection.close()
    if response.status != 200:
        raise AssertionError(f"the fixture answered {response.status} to {path}")
    return value


# The provided service


def by_grant(method, operation, body=None, *, organization="org-a", caller=CALLER, destination="support",
             direction="call", grant=None, interface="fp.mail.receiver", major=1, headers=None, sent=None,
             unavailable=False, raw=None, account=None):
    """Call an operation the way the Gateway forwards it, with a token that the stand-in will verify once. With an
    account, the verification names this member instead of a grant."""
    data = raw if raw is not None else b"" if body is None else json.dumps(body).encode()
    value = secrets.token_urlsafe(32)
    platform("POST", "/fixture/tokens", {
        "token": value, "unavailable": unavailable,
        "request": {"method": method, "operation": operation,
                    "contentDigest": base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")},
        "call": {"callId": str(uuid.uuid4()), "depth": 1, "organizationId": organization, "callerPluginId": caller,
                 "interface": interface, "major": major,
                 **({"memberId": account} if account else {
                     "grant": {"grantId": grant or str(uuid.uuid4()), "revision": 1, "destinationId": destination,
                               "direction": direction}})}})
    return call(method, PREFIX + "/mail-receiver" + operation, raw=data if sent is None else sent,
                headers={"X-FP-Service-Call": value, "Content-Type": "application/json", **(headers or {})})


def deliver(body, **options):
    return by_grant("POST", "/deliveries", body, **options)


def message(**changes):
    """A delivery with every required field, and one that this version of the plugin does not know."""
    name = str(uuid.uuid4())
    return {"deliveryId": str(uuid.uuid4()), "contentDigest": hashlib.sha256(name.encode()).hexdigest(),
            "messageId": name, "routeId": ROUTE, "routeRevision": 1, "receivedAt": "2026-01-02T03:04:05Z",
            "test": False, "hops": 0, "envelope": {"routedAddress": "support@example.test"},
            "headers": {"from": [{"address": "customer@example.test"}], "subject": "Printer"},
            "security": {"senderVerified": False, "checks": []}, "text": {"value": "It is on fire", "bytes": 13},
            "attachments": [], "attachmentsOmitted": False, "aLaterField": 1, **changes}


def records(organization="org-a"):
    return call("GET", PREFIX + "/mail-records", auth=token(ALICE, organization))[1]["records"]


def member(path, organization="org-a", decision="allow", route="mail-receiver"):
    return call("GET", PREFIX + "/mail-receiver" + path, auth=token(ALICE, organization, decision, route))


def set_open(name, value):
    return call("PUT", PREFIX + "/mail-destinations/" + name, auth=token(ALICE, "org-a"), body={"open": value})


def destinations():
    wait()
    status, body = member("/destinations")
    expect("a member sees two destinations",
           (status, [(item["destinationId"], item["availability"]) for item in body["items"]]),
           (200, [("engineering", "available"), ("support", "available")]))
    first = member("/destinations?limit=1")[1]
    second = member("/destinations?after=" + first["next"])[1]
    expect("destinations come in pages", (len(first["items"]), second["items"][0]["destinationId"], "next" in second),
           (1, "support", False))
    expect("an invalid page size is 400", member("/destinations?limit=101")[0], 400)
    expect("one destination", member("/destinations/support")[1]["label"], "Customer Support")
    expect("an unknown destination is 404", member("/destinations/other")[0], 404)
    expect("a denied member sees none", member("/destinations", decision="deny")[0], 403)
    expect("the delegation of another route is refused", member("/destinations", route="api")[0], 403)
    expect("the state for the mail application has no label", by_grant("GET", "/destination"),
           (200, {"availability": "available", "limits": {"maxMessageBytes": 26214400, "acceptsAttachments": False}}))
    expect("the state of a destination that is gone", by_grant("GET", "/destination", destination="gone"),
           (404, {"code": "DESTINATION_GONE"}))


def deliveries():
    first = message()
    status, receipt = deliver(first)
    expect("a delivery is accepted", (status, receipt["deliveryId"], receipt["disposition"]),
           (200, first["deliveryId"], "accepted"))
    expect("a repeat has one effect", deliver({**first, "routeRevision": 2, "headers": {}}),
           (200, {**receipt, "disposition": "already-accepted"}))
    expect("a changed repeat is a conflict", deliver({**first, "contentDigest": "0" * 64}),
           (409, {"code": "DELIVERY_CONFLICT"}))
    together = message()
    with ThreadPoolExecutor(2) as pool:
        answers = [body for _, body in pool.map(deliver, [together, together])]
    expect("two at once have one effect",
           (sorted(body.get("disposition", "") for body in answers), len({body.get("reference") for body in answers})),
           (["accepted", "already-accepted"], 1))
    expect("a correlated message joins the record", deliver(message(correlation=first["messageId"]))[1]["reference"],
           receipt["reference"])
    related = {"correlation": first["messageId"]}
    for label, body, options in [
            ("another application", message(**related), {"caller": "org.example.other"}),
            ("another organization", message(**related), {"organization": "org-b"}),
            ("another route", message(**related, routeId=str(uuid.uuid4())), {}),
            ("another destination", message(**related), {"destination": "engineering"}),
            ("an unknown correlation", message(correlation="unknown"), {}),
            ("a test message", message(**related, test=True), {})]:
        status, body = deliver(body, **options)
        expect(f"{label} gets a record of its own", (status, body["reference"] != receipt["reference"]), (200, True))
    expect("the same ID in another organization is another delivery",
           deliver(first, organization="org-b")[1]["disposition"], "accepted")
    odd = message(headers={"subject": "a" + chr(0) + chr(0xD800)}, text={"value": chr(0), "bytes": 1})
    expect("text that PostgreSQL cannot store is cleaned", deliver(odd)[0], 200)
    expect("a message without headers", deliver(message(headers={}))[0], 200)
    large = message(text={"value": "x" * (1024 * 1024), "bytes": 2000000, "truncated": True})
    expect("a large message", deliver(large)[0], 200)
    reference = deliver(message(text={"bytes": 0}, html={"value": "<p>Hi</p>", "bytes": 9}))[1]["reference"]
    expect("a message only in HTML is marked as incomplete",
           [item["incomplete"] for item in records() if item["id"] == reference], [True])
    expect("a long correlation is no reason to refuse", deliver(message(correlation="c" * 200))[0], 200)
    listed = records()
    expect("a member sees the record with its messages",
           [(item["subject"], item["sender"], item["messages"], item["incomplete"])
            for item in listed if item["id"] == receipt["reference"]],
           [("Printer", "customer@example.test", 2, False)])
    expect("a test is marked", sum(item["test"] for item in listed), 1)
    expect("another organization sees only its own", len(records("org-b")), 2)
    expect("closing a destination", set_open("support", False)[1]["availability"], "unavailable")
    expect("the state says closed", by_grant("GET", "/destination")[1]["code"], "CLOSED")
    expect("a closed destination accepts nothing new", deliver(message()), (503, {"code": "DESTINATION_UNAVAILABLE"}))
    expect("a repeat is still answered", deliver(first)[1]["disposition"], "already-accepted")
    expect("opening it again", set_open("support", True)[1]["availability"], "available")


def refused():
    before = len(records())
    path = PREFIX + "/mail-receiver/deliveries"
    own = token(ALICE, "org-a", route="mail-receiver")
    expect("no token is 401", call("POST", path, body=message())[0], 401)
    expect("an unknown token is 403", call("POST", path, body=message(), headers={"X-FP-Service-Call": "x" * 43})[0], 403)
    expect("a member cannot deliver", call("POST", path, body=message(), auth=own)[0], 401)
    expect("another body than the verified one is 403", deliver(message(), sent=json.dumps(message()).encode())[0], 403)
    expect("a call by grant with a member's delegation is 403",
           deliver(message(), headers={"Authorization": "Bearer " + own})[0], 403)
    expect("another direction is 403", deliver(message(), direction="return")[0], 403)
    expect("another interface is 403", deliver(message(), interface="fp.content.provider")[0], 403)
    expect("another major version is 403", deliver(message(), major=2)[0], 403)
    expect("no decision is 503", deliver(message(), unavailable=True)[0], 503)
    expect("a destination that is gone", deliver(message(), destination="gone"), (404, {"code": "DESTINATION_GONE"}))
    for label, changes in [("a missing ID", {"deliveryId": None}), ("a wrong digest", {"contentDigest": "x"}),
                           ("a number as test", {"test": 1}), ("no list of attachments", {"attachments": {"a": 1}})]:
        expect(f"{label} is refused for good", deliver(message(**changes)), (422, {"code": "MESSAGE_REJECTED"}))
    attached = [{"attachmentId": "a1", "mediaType": "text/plain", "size": 5, "sha256": "0" * 64, "scanned": False}]
    expect("attachments are refused and not dropped", deliver(message(attachments=attached)),
           (422, {"code": "ATTACHMENTS_REJECTED"}))
    expect("a message over the limit is refused", deliver(message(text={"bytes": 26214401})),
           (422, {"code": "MESSAGE_TOO_LARGE"}))
    expect("a request over 4 MiB is 413", deliver(message(filler="x" * 4194304))[0], 413)
    expect("nothing of this was stored", len(records()), before)


def withdrawn():
    """tests/run.sh holds a lock, so the verification is more than 4 seconds old when the delivery can go on."""
    grant = str(uuid.uuid4())
    platform("POST", "/fixture/script", {"grants": {grant: granted("withdrawn", "GRANT_WITHDRAWN")}})
    started = time.monotonic()
    expect("a grant withdrawn before the commit", deliver(message(headers={"subject": "Too late"}), grant=grant),
           (503, {"code": "DESTINATION_UNAVAILABLE"}))
    expect("the delivery had to wait", time.monotonic() - started > 4, True)
    expect("it left nothing behind", [item for item in records() if item["subject"] == "Too late"], [])


def delivered():
    wait()
    expect("records survive a restart", any(item["subject"] == "Printer" for item in records()), True)


# The used service


def overview():
    return call("GET", PREFIX + "/outbox", auth=token(ALICE, "org-a"))[1]


def until(name, *states):
    for _ in range(60):
        found = next(item for item in overview()["messages"] if item["id"] == name)
        if found["state"] in states:
            return found
        time.sleep(0.5)
    raise AssertionError(f"the message stayed {found}")


def finished(name):
    return until(name, "accepted", "held", "failed")


def submit(text, name=None):
    name = name or str(uuid.uuid4())
    return name, call("PUT", PREFIX + "/outbox/" + name, auth=token(ALICE, "org-a"), body={"text": text})


def choose(grant):
    return call("PUT", PREFIX + "/connection", auth=token(ALICE, "org-a"),
                body={"grantId": grant, "provider": PROVIDER, "destination": "support"})


def granted(state, reason=None, **changes):
    """The platform's answer about a grant of this plugin, which names what the grant is for."""
    return {"state": state, **({"reason": reason} if reason else {}), "revision": 1,
            "consumer": PREFIX.rsplit("/", 1)[1], "provider": PROVIDER, "interface": "fp.mail.receiver", "major": 1,
            "destinationId": "support", "directions": ["call"], **changes}


def script(**values):
    platform("POST", "/fixture/script", values)


def decide(name, state):
    return call("PUT", PREFIX + f"/outbox/{name}/state", auth=token(ALICE, "org-a"), body={"state": state})


def sent_for(name):
    requests = platform("GET", "/fixture/requests")["requests"]
    return [item["body"] for item in requests if item["body"].get("deliveryId") == name]


def outbox():
    wait()
    expect("without a provider the plugin works", overview(), {"connection": None, "messages": []})
    expect("nothing can be sent without a connection", submit("Hello")[1][0], 400)
    grant, other = str(uuid.uuid4()), str(uuid.uuid4())
    expect("an unknown grant cannot be chosen", choose(grant)[0], 400)
    for label, changes in [("consumer", {"consumer": "org.example.other"}), ("provider", {"provider": "org.example.other"}),
                           ("interface", {"interface": "fp.content.provider"}), ("major version", {"major": 2}),
                           ("destination", {"destinationId": "engineering"})]:
        script(grants={grant: granted("valid", **changes)})
        expect(f"a grant for another {label} cannot be chosen", choose(grant)[0], 400)
    expect("none of them was stored", overview()["connection"], None)
    script(grants={grant: granted("requested", "NOT_CONFIRMED")})
    expect("a requested grant can be chosen", (choose(grant)[0], overview()["connection"]["state"]), (200, "requested"))
    name, answer = submit("Hello")
    expect("a message is stored first", answer, (200, {"id": name, "state": "queued"}))
    expect("submitting again changes nothing", submit("Hello", name)[1][0], 200)
    expect("the same ID for another text is refused", submit("Other", name)[1][0], 400)
    script(grants={grant: granted("valid")},
           answers=[{"drop": True}, {"status": 503, "body": {"code": "RECEIVER_BUSY"}}])
    expect("it arrives after a lost answer and a busy receiver", finished(name)["state"], "accepted")
    bodies = sent_for(name)
    expect("every attempt was the same delivery", (len(bodies), all(body == bodies[0] for body in bodies)), (3, True))
    expect("only a held message can be decided about", decide(name, "queued")[0], 400)
    script(answers=[{"status": 422, "body": {"code": "MESSAGE_REJECTED"}}])
    final = finished(submit("Refused")[0])
    expect("a refusal of the receiver is final", (final["state"], final["code"], final["attempts"]),
           ("failed", "MESSAGE_REJECTED", 1))
    script(answers=[{"status": 404, "body": {"code": "DESTINATION_GONE"}}])
    name = submit("Gone")[0]
    final = finished(name)
    expect("a destination that is gone holds the message", (final["state"], final["code"]), ("held", "DESTINATION_GONE"))
    expect("a person tries it again", decide(name, "queued"), (200, {"id": name, "state": "queued"}))
    expect("it arrives as the same delivery", (finished(name)["state"], len(sent_for(name))), ("accepted", 2))
    script(answers=[{"drop": True}, {"status": 404, "body": {"code": "DESTINATION_GONE"}}])
    name = submit("Uncertain")[0]
    final = finished(name)
    expect("a held message says that it may have arrived", (final["state"], final["mayHaveArrived"]), ("held", True))
    expect("a person gives it up", (decide(name, "discarded")[0], until(name, "discarded")["state"]), (200, "discarded"))
    script(grants={grant: granted("withdrawn", "GRANT_WITHDRAWN"), other: granted("valid")})
    name = submit("Withdrawn")[0]
    final = finished(name)
    expect("a withdrawn grant holds the message", (final["state"], final["code"], sent_for(name)),
           ("held", "GRANT_WITHDRAWN", []))
    expect("another grant can be chosen", choose(other)[0], 200)
    expect("a held message does not follow to it", (finished(name)["state"], sent_for(name)), ("held", []))
    for number in range(21):
        submit(f"Later {number}")
    expect("a held message stays in the list when many are newer",
           [item["state"] for item in overview()["messages"] if item["id"] == name], ["held"])
    script(grants={other: granted("paused", "PROVIDER_INACTIVE")})
    name = submit("Waiting")[0]
    for _ in range(20):
        waiting = until(name, "queued")
        if waiting["code"]:
            break
        time.sleep(0.5)
    expect("a provider that is away keeps the message waiting", (waiting["state"], waiting["code"]),
           ("queued", "PROVIDER_INACTIVE"))
    script(grants={other: granted("valid")})


def sent():
    wait()
    waiting = next(item for item in overview()["messages"] if item["text"] == "Waiting")
    expect("a waiting message survives a restart and arrives", until(waiting["id"], "accepted")["state"], "accepted")


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
