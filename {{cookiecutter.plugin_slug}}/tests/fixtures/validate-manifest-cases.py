"""Check that validate-manifest.py refuses settings declarations that the Registry refuses, and the contract of an
offered capability that nobody could call.
Usage: validate-manifest-cases.py SCHEMA MANIFEST"""
import json
import pathlib
import subprocess
import sys
import tempfile

validator = pathlib.Path(__file__).with_name("validate-manifest.py")
package = pathlib.Path(sys.argv[2]).parent
manifest = json.load(open(sys.argv[2], encoding="utf-8"))
own = manifest["id"] + ".x"


def setting(name):
    return {"id": name, "title": "Example", "description": "Example setting.", "type": "boolean", "levels": ["personal"]}


def check(name, changed, refusal, contracts):
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder)
        for path, data in contracts.items():
            target = root / path.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (root / "manifest.json").write_text(json.dumps({**manifest, **changed}), encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", validator, sys.argv[1], root / "manifest.json"],
                                capture_output=True, text=True)
    errors = [line for line in result.stdout.splitlines() if line.startswith("ERROR")]
    if refusal is None:
        assert result.returncode == 0, (name, result.stdout, result.stderr)
    else:
        assert result.returncode == 1 and len(errors) == 1 and refusal in errors[0], (name, result.stdout, result.stderr)


offered = [item["contract"]["path"] for item in manifest["capabilities"]["provided"]]
contracts = {path: (package / path.lstrip("/")).read_bytes() for path in offered}
for name, settings, refusal in (
    ("a setting beneath the plugin ID", [setting(own)], None),
    ("a setting outside the plugin's namespace", [setting("com.example-other.example")], "must be beneath"),
    ("a setting declared twice", [setting(own), {**setting(own), "title": "Other"}], "is declared more than once"),
):
    check(name, {"settings": settings}, refusal, contracts)
print("PASS a setting outside the plugin's namespace, or declared twice, is refused")

route = manifest["registrations"]["routes"][0]
capability = {"id": own, "version": "1.0.0", "route": route["id"], "contract": {**route["contract"], "path": "/x.json"}}
offer = {"capabilities": {**manifest["capabilities"], "provided": [capability]}}
for name, contract, refusal in (
    ("a path below the offered route", json.dumps({"paths": {"/greeting": {}}}), None),
    ("a full address", json.dumps({"paths": {route["prefix"] + "/greeting": {}}}), "below the offered route"),
    ("a missing file", None, "is not beside the manifest"),
    ("a file in YAML", "openapi: 3.1.0", "in JSON that has paths"),
    ("a file without paths", json.dumps({"openapi": "3.1.0"}), "in JSON that has paths"),
    ("a file with empty paths", json.dumps({"paths": {}}), "in JSON that has paths"),
    ("a list", "[]", "in JSON that has paths"),
):
    check(name, offer, refusal, {} if contract is None else {"/x.json": contract.encode()})
print("PASS an offered contract that is missing, no JSON, without paths or with full addresses is refused")
