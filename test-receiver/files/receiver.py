"""Service test of the test receiver's modes. tests/run.sh of the built project runs it after the example's own cases."""
import hashlib
import http.client
import sys
import time
import uuid

from service import ALICE, PREFIX, call, expect, token, wait
from services import by_grant, deliver, message, platform

NORMAL = {"mode": "normal", "remaining": None, "seconds": 1, "code": "MESSAGE_REJECTED", "maxMessageBytes": 26214400,
          "acceptsAttachments": True}


def tester(method, path, body=None, route="test"):
    return call(method, PREFIX + "/test" + path, auth=token(ALICE, "org-t", route=route), body=body)


def mode(name="normal", destination="support", **changes):
    status, _ = tester("PUT", "/modes/" + destination, {**NORMAL, "mode": name, **changes})
    if status != 200:
        raise AssertionError(f"mode {name}: {status}")


def send(body, **options):
    """Like the platform: a broken connection is an unknown outcome."""
    try:
        return deliver(body, organization="org-t", **options)
    except (http.client.HTTPException, ConnectionError):
        return "unknown", None


def report(name=None):
    value = tester("GET", "/report")[1]
    return value if name is None else {key: [item for item in rows if item.get("deliveryId") == name] for key, rows in value.items()}


def once(label, body, outcomes, stored=1):
    """The delivery has the given attempts and one effect, or none."""
    found = report(body["deliveryId"])
    expect(label, ([item["outcome"] for item in found["attempts"]], len(found["deliveries"])), (outcomes, stored))


def receiver():
    wait()
    expect("the modes need their own permission", tester("GET", "/modes", route="api")[0], 403)
    expect("an unknown mode is refused", tester("PUT", "/modes/support", {**NORMAL, "mode": "other"})[0], 400)
    expect("an unknown destination is refused", tester("PUT", "/modes/other", NORMAL)[0], 404)

    mode("drop-after", remaining=1)
    body = message()
    expect("drop-after gives no answer", send(body)[0], "unknown")
    expect("the repeat is already accepted", send(body)[1]["disposition"], "already-accepted")
    once("drop-after has one effect", body, ["DROPPED_AFTER", "already-accepted"])
    mode("gone")
    expect("a stored delivery is known when the destination is gone", send(body)[1]["disposition"], "already-accepted")

    mode("drop-before", remaining=2)
    body = message()
    expect("drop-before gives no answer", [send(body)[0], send(body)[0]], ["unknown", "unknown"])
    once("drop-before stores nothing", body, ["DROPPED_BEFORE"] * 2, 0)
    expect("the repeat is accepted", send(body)[1]["disposition"], "accepted")
    once("drop-before has one effect in the end", body, ["DROPPED_BEFORE"] * 2 + ["accepted"])

    mode("busy", seconds=7)
    body = message()
    expect("busy says when to try again", send(body), (503, {"code": "RECEIVER_BUSY", "retryAfterSeconds": 7}))
    expect("the other destination is not affected", send(message(), destination="engineering")[0], 200)
    mode("reject", code="LOOP_DETECTED")
    expect("reject uses the chosen code", send(body), (422, {"code": "LOOP_DETECTED"}))
    mode("gone")
    expect("gone", send(body), (404, {"code": "DESTINATION_GONE"}))
    expect("gone for the state too", by_grant("GET", "/destination", organization="org-t")[0], 404)
    listed = call("GET", PREFIX + "/mail-receiver/destinations", auth=token(ALICE, "org-t", route="mail-receiver"))[1]
    expect("gone for a member too", [item["destinationId"] for item in listed["items"]], ["engineering"])
    mode("unauthorized-after")
    expect("unauthorized-after", send(body), (503, {"code": "DESTINATION_UNAVAILABLE"}))
    once("none of this stored anything", body, ["RECEIVER_BUSY", "LOOP_DETECTED", "DESTINATION_GONE", "DESTINATION_UNAVAILABLE"], 0)

    mode(maxMessageBytes=10)
    expect("the state names the chosen limit", by_grant("GET", "/destination", organization="org-t")[1]["limits"]["maxMessageBytes"], 10)
    expect("a message over the chosen limit", send(body), (422, {"code": "MESSAGE_TOO_LARGE"}))
    mode(acceptsAttachments=False)
    attached = message(attachments=[{"attachmentId": "a1", "mediaType": "text/plain", "size": 5, "scanned": False,
                                     "sha256": hashlib.sha256(b"Hello").hexdigest()}])
    expect("attachments refused", send(attached), (422, {"code": "ATTACHMENTS_REJECTED"}))

    mode("slow-after", seconds=2)
    started = time.monotonic()
    expect("slow-after answers", send(body)[1]["disposition"], "accepted")
    expect("after the chosen time", time.monotonic() - started >= 2, True)
    grant = str(uuid.uuid4())
    platform("POST", "/fixture/script", {"grants": {grant: {"state": "withdrawn", "reason": "GRANT_WITHDRAWN", "revision": 2,
        "consumer": "org.example.mail", "provider": PREFIX.rsplit("/", 1)[1], "interface": "fp.mail.receiver", "major": 1,
        "destinationId": "support", "directions": ["call"]}}})
    mode("slow-before", seconds=5)
    late = message()
    expect("a grant withdrawn while slow-before waits", send(late, grant=grant), (503, {"code": "DESTINATION_UNAVAILABLE"}))
    once("it stored nothing", late, ["DESTINATION_UNAVAILABLE"], 0)
    mode()

    grant = str(uuid.uuid4())
    text = "x" * 3000000  # More than one range.
    platform("POST", "/fixture/script", {"parts": {"text": text, "a1": "Hello"}, "grants": {grant: {
        "state": "valid", "revision": 1, "consumer": "org.example.mail", "provider": PREFIX.rsplit("/", 1)[1],
        "interface": "fp.mail.receiver", "major": 1, "destinationId": "support", "directions": ["call", "return"]}}})
    attached["html"] = {"bytes": 4}
    attached["attachments"].append({**attached["attachments"][0], "attachmentId": "empty", "size": 0,
                                    "sha256": hashlib.sha256(b"").hexdigest()})
    platform("POST", "/fixture/script", {"answers": [{"status": 503, "body": {"code": "BUSY"}}]})
    expect("a delivery with parts", send(attached, grant=grant)[1]["disposition"], "accepted")
    for _ in range(60):
        parts = {item["partId"]: (item["state"], item["code"], item["size"], item["sha256"]) for item in report(attached["deliveryId"])["parts"]}
        if all(item[0] != "waiting" for item in parts.values()):
            break
        time.sleep(0.5)
    expect("parts are read back in ranges also after a 503, an empty one is left out and a missing one is named", parts, {
        "a1": ("read", None, 5, hashlib.sha256(b"Hello").hexdigest()), "html": ("failed", "STATUS_404", None, None),
        "text": ("read", None, 3000000, hashlib.sha256(text.encode()).hexdigest())})
    sends()
    mode("busy", destination="engineering", seconds=3)


def sends():
    grant, operation, conversation = (str(uuid.uuid4()) for _ in range(3))
    platform("POST", "/fixture/script", {"grants": {grant: {
        "state": "valid", "revision": 1, "consumer": PREFIX.rsplit("/", 1)[1], "provider": "org.example.mail",
        "interface": "org.example.mail.submission", "major": 1, "destinationId": "desk", "directions": ["call"]}}})
    sender = {"status": 200, "body": {"availability": "available", "address": "Support@example.test"}}
    queued = {"status": 200, "body": {"operationId": operation, "status": "queued", "conversationId": conversation}}
    content = {"to": [{"address": "customer@example.test"}], "subject": "Answer", "text": "Hello", "automatic": False}

    def ask(action="send", name=operation, using=grant, **changes):
        return tester("PUT", "/messages/" + name, {"grantId": using, "action": action, "content": content, **changes})

    def answers(*values):
        platform("POST", "/fixture/script", {"answers": list(values)})
    expect("sending needs the permission of the tests",
           tester("PUT", "/messages/" + operation, {"grantId": grant, "action": "send", "content": {}}, route="api")[0], 403)
    expect("an unknown action is refused", [ask("other")[0], ask([])[0]], [400, 400])
    answers(sender, {"drop": True})
    expect("a lost answer is unknown", ask(), (200, {"class": "unknown", "code": "OUTCOME_UNKNOWN", "step": "send"}))
    early = message(correlation=conversation)
    send(early)
    expect("its conversation is not known yet", report(early["deliveryId"])["attempts"][0]["conversationId"], None)
    answers(sender, queued)
    expect("the repeat has the answer of the mail application", ask(), (200, {**queued, "step": "send"}))
    expect("an answer that came before belongs to it too", report(early["deliveryId"])["attempts"][0]["conversationId"], conversation)
    seen = [item for item in platform("GET", "/fixture/requests")["requests"] if item["operation"] == "/messages"]
    expect("both requests were the same message", [item["body"] for item in seen], [{**content, "operationId": operation}] * 2)
    answers({"status": 200, "body": {**queued["body"], "status": "relayed"}})
    expect("the state", ask("state", content={})[1]["body"]["status"], "relayed")
    answers({"status": 409, "body": {"code": "ALREADY_SENDING"}})
    expect("cancel", ask("cancel", content={}), 
           (200, {"status": 409, "body": {"code": "ALREADY_SENDING"}, "step": "cancel"}))
    answers({"status": 404, "body": {"code": "DESTINATION_GONE"}})
    expect("an address that is gone sends nothing", ask(name=str(uuid.uuid4()))[1]["step"], "destination")
    expect("a grant that nobody knows", ask(using=str(uuid.uuid4()), name=str(uuid.uuid4()))[1]["class"], "refused")
    row = next(item for item in tester("GET", "/report")[1]["messages"] if item["operationId"] == operation)
    expect("the report names the message", (row["requests"], row["conversationId"], row["code"]),
           (4, conversation, "ALREADY_SENDING"))
    for label, changes, known in (("belongs to the conversation", {}, conversation),
                                  ("to another address does not", {"envelope": {"routedAddress": "sales@example.test"}}, None)):
        reply = message(correlation=conversation, **changes)
        send(reply)
        expect("an answer " + label, report(reply["deliveryId"])["attempts"][0]["conversationId"], known)

    uploads(grant, answers, ask, sender)


def uploads(grant, answers, ask, sender):
    """One small attachment in one part and one large one in three, and a message with each."""
    def part(name, size, offset, length):
        return tester("PUT", "/attachments/" + name, {"grantId": grant, "size": size, "offset": offset, "length": length})
    small, large, size, step = str(uuid.uuid4()), str(uuid.uuid4()), 5000000, 2097152
    expect("a part over the limit is refused here", part(large, size, 0, step + 1)[0], 400)
    for name, total, count in ((small, 5, 1), (large, size, 3)):
        content = hashlib.shake_256(name.encode()).digest(total)
        whole = hashlib.sha256(content).hexdigest()
        for offset in range(0, total, step):
            stored = {"received": min(offset + step, total), "size": total}
            answers({"status": 200, "body": stored})
            expect(f"a part of {total} bytes from {offset} on", part(name, total, offset, step),
                   (200, {"status": 200, "body": stored, "sha256": whole}))
        seen = [item for item in platform("GET", "/fixture/requests")["requests"] if name in item["operation"]]
        expect("the parts are the content", [(item["operation"], item["body"]) for item in seen], [
            (f"/attachments/{name}?offset={offset}&size={total}",
             {"bytes": len(content[offset:offset + step]), "sha256": hashlib.sha256(content[offset:offset + step]).hexdigest()})
            for offset in range(0, total, step)])
        expect("so many parts", len(seen), count)
        listed = [{"attachmentId": name, "filename": "a.bin", "mediaType": "application/octet-stream"}]
        operation = str(uuid.uuid4())
        queued = {"status": 200, "body": {"operationId": operation, "status": "queued", "conversationId": str(uuid.uuid4())}}
        answers(sender, queued)
        expect("a message with the attachment", ask(name=operation, content={
            "to": [{"address": "customer@example.test"}], "subject": "File", "text": "Attached", "automatic": False,
            "attachments": listed})[1]["body"], queued["body"])
        seen = [item["body"] for item in platform("GET", "/fixture/requests")["requests"] if item["body"].get("operationId") == operation]
        expect("the message names it", [item["attachments"] for item in seen], [listed])
    answers({"status": 409, "body": {"code": "OFFSET_MISMATCH"}})
    expect("a wrong offset", part(large, size, step, 1)[1]["body"], {"code": "OFFSET_MISMATCH"})
    answers({"drop": True})
    expect("a lost answer for a part is unknown", part(large, size, 0, 1)[1]["class"], "unknown")
    row = next(item for item in tester("GET", "/report")[1]["uploads"] if item["attachmentId"] == large)
    expect("the report names the attachment", (row["size"], row["requests"], row["code"]), (size, 5, "OUTCOME_UNKNOWN"))


def kept():
    wait()
    expect("a mode survives a restart", tester("GET", "/modes")[1]["engineering"]["mode"], "busy")
    expect("the attempts too", len(report()["attempts"]) > 10, True)


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
