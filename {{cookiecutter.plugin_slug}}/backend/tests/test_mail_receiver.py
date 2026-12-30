import json
import uuid

import pytest

from fp_plugin_api.mail_receiver import Refusal, parse

DELIVERY = {
    "deliveryId": str(uuid.uuid4()), "contentDigest": "a" * 64, "messageId": "m1", "routeId": str(uuid.uuid4()),
    "routeRevision": 1, "receivedAt": "2026-01-02T03:04:05Z", "test": False, "hops": 0,
    "envelope": {"routedAddress": "support@example.test"}, "headers": {}, "attachmentsOmitted": False,
    "security": {"senderVerified": False, "checks": []}, "attachments": [],
}


def read(**changes):
    return parse(json.dumps({**DELIVERY, **changes}).encode())


def test_every_header_and_the_text_can_be_missing():
    delivery = read()
    assert (delivery.sender, delivery.subject, delivery.text, delivery.size) == ("", "", "", 0)


def test_unknown_fields_are_ignored():
    assert read(later={"a": 1}).identity() == read().identity()


def test_the_size_counts_text_html_and_attachments():
    attachment = {"attachmentId": "a1", "mediaType": "text/plain", "size": 5, "sha256": "0" * 64, "scanned": False}
    assert read(text={"value": "ab", "bytes": 2}, html={"bytes": 3}, attachments=[attachment]).size == 10


@pytest.mark.parametrize("changes", [
    {"deliveryId": "x"}, {"contentDigest": "A" * 64}, {"contentDigest": 1}, {"messageId": "a b"}, {"test": "false"},
    {"receivedAt": "2026-01-02T03:04:05"}, {"attachments": None}, {"headers": []}, {"text": {"value": 1}},
    {"text": {"bytes": -1}}, {"receivedAt": 1},
])
def test_refuses_what_the_contract_does_not_allow(changes):
    with pytest.raises(Refusal, match="MESSAGE_REJECTED"):
        read(**changes)


def test_a_correlation_is_only_a_hint():
    assert read(correlation="c" * 200).correlation == "c" * 200
    for unusable in ("c" * 201, "", "a b", 1, None):
        assert read(correlation=unusable).correlation is None


@pytest.mark.parametrize(("changes", "incomplete"), [
    ({}, False),
    ({"text": {"value": "ab", "bytes": 2}, "html": {"bytes": 9}}, False),
    ({"text": {"value": "ab", "bytes": 9, "truncated": True}}, True),
    ({"text": {"bytes": 9}}, True),
    ({"html": {"value": "<p>ab</p>", "bytes": 9}}, True),
])
def test_missing_content_is_marked(changes, incomplete):
    assert read(**changes).incomplete is incomplete


def test_every_form_of_an_rfc_3339_time_is_accepted():
    for text in ("2026-01-02t03:04:05z", "2016-12-31T23:59:60Z", "2016-12-31T23:59:60.5+00:00",
                 "2026-01-02T03:04:05.123Z"):
        assert read(receivedAt=text).received_at.tzinfo is not None


def test_refuses_what_is_no_object():
    for data in (b"", b"[]", b"1", b"\xff", b"[" * 100000):
        with pytest.raises(Refusal, match="MESSAGE_REJECTED"):
            parse(data)
