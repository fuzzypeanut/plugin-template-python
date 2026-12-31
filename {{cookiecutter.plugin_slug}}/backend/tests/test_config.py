import json

import pytest

from fp_plugin_api.main import config

# The members the deployment controller writes into application.json when it enrolls the workload.
CONTROLLER = {
    "databaseUrl": "postgres://fp_plugin_r:secret@postgres:5432/fp_plugin",
    "authorizationOrigin": "https://authorization:8443/",
    "workloadIdentity": "fp.workload.abc",
}


def test_config_reads_the_controllers_camel_case_members():
    assert config(json.dumps(CONTROLLER)) == CONTROLLER


@pytest.mark.parametrize("text", [
    json.dumps({"database_url": CONTROLLER["databaseUrl"], "authorization_origin": CONTROLLER["authorizationOrigin"],
                "workload_identity": CONTROLLER["workloadIdentity"]}),
    json.dumps({**CONTROLLER, "extra": "x"}),
    json.dumps({key: value for key, value in CONTROLLER.items() if key != "databaseUrl"}),
    json.dumps({**CONTROLLER, "databaseUrl": 1}),
    json.dumps([CONTROLLER]),
])
def test_config_refuses_any_other_shape(text):
    with pytest.raises(ValueError, match=r"invalid application\.json"):
        config(text)


def test_config_accepts_the_services_entry_and_nothing_else_in_it():
    known = {**CONTROLLER, "services": {"origin": "https://gateway:8445"}}
    assert config(json.dumps(known)) == known
    for services in ({}, {"origin": 1}, {"origin": "https://gateway:8445", "extra": "x"}, "https://gateway:8445", None):
        with pytest.raises(ValueError, match=r"invalid application\.json"):
            config(json.dumps({**CONTROLLER, "services": services}))


def test_config_accepts_the_audit_writer_of_the_service_and_nothing_else_in_it():
    audit = {"origin": "https://audit:8443", "issuer": "fp.workload.abc", "key": "key"}
    known = {**CONTROLLER, "organization": "org-a", "audit": audit}
    assert config(json.dumps(known)) == known
    for wrong in ({"audit": {**audit, "extra": "x"}}, {"audit": {**audit, "key": 1}}, {"audit": {"key": "key"}},
                  {"audit": None}, {"audit": True}, {"organization": 1}, {"organization": None}):
        with pytest.raises(ValueError, match=r"invalid application\.json"):
            config(json.dumps({**known, **wrong}))


def test_config_refuses_a_non_workload_identity():
    with pytest.raises(ValueError, match="invalid workload identity"):
        config(json.dumps({**CONTROLLER, "workloadIdentity": "fp.user.abc"}))
