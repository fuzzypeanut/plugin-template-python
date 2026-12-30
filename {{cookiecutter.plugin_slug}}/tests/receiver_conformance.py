"""The platform's conformance checks for a receiver of email (contracts/conformance/mail_receiver.py), run by tests/run.sh.

The platform is the stand-in in tests/fixtures/authorization.py. The checks use organizations of their own.
"""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, "/contracts/conformance")
from mail_receiver import Answer, check_receiver  # noqa: E402

from service import ALICE, PREFIX, call, token, wait  # noqa: E402
import services  # noqa: E402

ORGANIZATION, OTHER = "org-conformance", "org-conformance-other"
RESTART = Path("/restart")


def answered(result):
    """call() has already read the body as JSON, or failed."""
    status, value = result
    return Answer(status, {}, b"" if value is None else json.dumps(value).encode())


def by_grant(asked):
    member = token(ALICE, asked.organization, route="mail-receiver")
    return answered(services.by_grant(
        asked.method, asked.operation, raw=asked.body, organization=asked.organization, caller=asked.caller,
        destination=asked.destination, direction=asked.direction, grant=asked.grant, interface=asked.interface, major=asked.major,
        account=ALICE if asked.for_member else None, headers={"Authorization": "Bearer " + member} if asked.for_member else None))


def by_member(operation, allowed):
    return answered(services.member(operation, ORGANIZATION, "allow" if allowed else "deny"))


def without_token(method, operation, body, member):
    return answered(call(method, PREFIX + "/mail-receiver" + operation, raw=body, headers={"Content-Type": "application/json"},
                         auth=token(ALICE, ORGANIZATION, route="mail-receiver") if member else None))


def effects(destination):
    """The messages in the records. The example stores them before it answers, so there is no job to wait for."""
    # The page shows only the 50 newest records. Tests that make more than that need another way to count.
    return sum(item["messages"] for item in services.records(ORGANIZATION) if item["destination"] == destination)


def set_open(value):
    status, _ = call("PUT", PREFIX + "/mail-destinations/support", auth=token(ALICE, ORGANIZATION), body={"open": value})
    if status != 200:
        raise AssertionError(f"the destination could not be changed: {status}")


def restart():
    """tests/run.sh waits for this file, restarts the container and removes the file."""
    (RESTART / "now").touch()
    for _ in range(60):
        if not (RESTART / "now").exists():
            return wait()
        time.sleep(1)
    raise AssertionError("the plugin was not restarted")


check_receiver(by_grant=by_grant, by_member=by_member, without_token=without_token, destination="support",
               organization=ORGANIZATION, other_destination="engineering", other_organization=OTHER, effects=effects,
               set_open=set_open, restart=restart)
