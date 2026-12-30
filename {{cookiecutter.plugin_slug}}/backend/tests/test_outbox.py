import asyncio
import datetime
import json
import uuid

import pytest
from fuzzypeanut_sdk.services import Answer, Refused, Retry, Unavailable, Unknown

from fp_plugin_api.outbox import attempt, delivery, outcome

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
    assert asyncio.run(attempt(Platform(result), ROW))[:2] == (state, code)


def test_a_code_from_outside_is_bounded():
    assert outcome(ROW["id"], 503, {"code": "x" * 65}) == ("queued", "UNEXPECTED_ANSWER")
    assert outcome(ROW["id"], 503, []) == ("queued", "UNEXPECTED_ANSWER")
