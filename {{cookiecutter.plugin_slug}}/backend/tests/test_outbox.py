import asyncio
import datetime
import json
import uuid

import pytest
from fuzzypeanut_sdk.services import Answer, Refused, Retry, Unavailable, Unknown

from fp_plugin_api.outbox import asked_pause, attempt, delivery, outcome

ROW = {"id": uuid.uuid4(), "grant_id": uuid.uuid4(), "body": "Hello", "attempts": 1,
       "created_at": datetime.datetime(2026, 1, 2, tzinfo=datetime.UTC)}


class Platform:
    def __init__(self, result):
        self.result = result

    def call(self, grant, method, operation, *, body, content_type):
        assert (grant, method, operation, content_type) == (
            str(ROW["grant_id"]), "POST", "/deliveries", "application/json")
        assert body == delivery(ROW)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def answer(status, value):
    return Answer(status, json.dumps(value).encode(), "application/json", None, None)


@pytest.mark.parametrize(("result", "state", "code"), [
    (answer(200, {"deliveryId": str(ROW["id"]), "disposition": "accepted"}), "accepted", None),
    (answer(200, {"deliveryId": str(ROW["id"]), "disposition": "already-accepted"}), "accepted", None),
    (answer(200, {"deliveryId": str(uuid.uuid4()), "disposition": "accepted"}), "queued", "UNEXPECTED_ANSWER"),
    (Answer(200, b"not json", None, None, None), "queued", "UNEXPECTED_ANSWER"),
    (answer(503, {"code": "RECEIVER_BUSY"}), "queued", "RECEIVER_BUSY"),
    (answer(404, {"code": "DESTINATION_GONE"}), "held", "DESTINATION_GONE"),
    (answer(409, {"code": "DELIVERY_CONFLICT"}), "failed", "DELIVERY_CONFLICT"),
    (answer(422, {"code": "MESSAGE_REJECTED"}), "failed", "MESSAGE_REJECTED"),
    (Retry("CALL_LIMIT"), "queued", "CALL_LIMIT"),
    (Unavailable("PROVIDER_INACTIVE"), "queued", "PROVIDER_INACTIVE"),
    (Unknown("OUTCOME_UNKNOWN"), "queued", "OUTCOME_UNKNOWN"),
    (Refused("NOT_CONFIRMED"), "queued", "NOT_CONFIRMED"),
    (Refused("GRANT_WITHDRAWN"), "held", "GRANT_WITHDRAWN"),
])
def test_every_answer_has_a_state(result, state, code):
    found = asyncio.run(attempt(Platform(result), ROW))
    assert (found.state, found.code) == (state, code)
    assert found.uncertain == (code in ("OUTCOME_UNKNOWN", "UNEXPECTED_ANSWER"))


def test_the_provider_can_ask_for_a_longer_pause():
    assert asked_pause("30", None) == 30
    assert asked_pause("30", {"retryAfterSeconds": 60}) == 60
    assert asked_pause("x", {"retryAfterSeconds": "60"}) == 0
    assert asked_pause("999999999", {}) == 86400
    busy = Answer(503, b'{"code": "RECEIVER_BUSY", "retryAfterSeconds": 600}', None, None, None)
    assert asyncio.run(attempt(Platform(busy), ROW)).pause == 600


def test_a_code_from_outside_is_bounded():
    for value in ({"code": "X" * 65}, {"code": "A" + chr(0)}, {"code": "BUSY\n"}, {"code": ""}, []):
        assert outcome(ROW["id"], 503, value) == ("queued", "UNEXPECTED_ANSWER")
