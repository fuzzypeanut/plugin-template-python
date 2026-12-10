import pytest

from fp_plugin_api.fault import Fault
from fp_plugin_api.greeting import MAX_CHARS, update, validate


def test_validates_greetings():
    assert validate("  Hi there  ") == "Hi there"
    assert validate("é" * MAX_CHARS) == "é" * MAX_CHARS
    for bad in ["   ", "line\nbreak", "é" * (MAX_CHARS + 1), 7]:
        with pytest.raises(Fault):
            validate(bad)


def test_accepts_only_a_json_object_with_one_string_message():
    assert update("application/json; charset=utf-8", b'{"message":"hi"}') == "hi"
    for content_type, data in [("text/plain", b'{"message":"hi"}'), ("application/json", b"not json"),
                               ("application/json", b'{"message":"hi","extra":1}'),
                               ("application/json", b'{"message":"a","message":"b"}'),
                               ("application/json", b'["hi"]'), (None, b'{"message":"hi"}')]:
        with pytest.raises(Fault):
            update(content_type, data)
