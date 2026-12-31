#!/usr/bin/env bash
# Template self-check: generate projects with default and awkward answers and the provider option, confirm
# invalid answers are refused, and confirm nothing was left unrendered. Runs cookiecutter in the pinned Python container.
# Usage: bash tools/check-template.sh [OUTPUT_DIR]   (OUTPUT_DIR receives the default project for further tests)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
bash tools/shared.sh check
out=${1:-$(mktemp -d)}
mkdir -p "$out"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/template:ro" -v "$out:/out" "$python" sh -ec '
pip install -q --disable-pip-version-check --target /tmp/cc cookiecutter==2.6.0
cc() { PYTHONPATH=/tmp/cc python -m cookiecutter --no-input /template "$@"; }
cd /out
cc >/dev/null
echo "PASS default answers generate hello-world"
mkdir awkward && cd awkward
cc plugin_name="Team Notes" publisher=io.github.someone github_owner=Some-One license=MIT \
   description="Notes with \"quotes\", <tags> & backslashes \\ for the team" >/dev/null
python - <<PY
import json, pathlib
root = pathlib.Path("team-notes")
manifest = json.loads((root / "plugin.json").read_text())
assert manifest["id"] == "io.github.someone.team-notes", manifest["id"]
assert manifest["services"][0]["image"]["repository"] == "ghcr.io/some-one/team-notes"
assert "\"quotes\"" in manifest["description"]
assert manifest["settings"] == [], "a plugin without settings declares an empty list"
json.loads((root / "api.openapi.json").read_text())
assert (root / "LICENSE").read_text().startswith("MIT License")
assert not (root / ".licenses").exists()
assert not (root / "greetings.openapi.json").exists(), "an application offers no capability of its own"
leftovers = [str(path) for path in root.rglob("*") if path.is_file() and "cookiecutter." in path.read_text(errors="ignore")]
assert not leftovers, leftovers
print("PASS awkward answers render valid JSON, the chosen license and no leftover template variables")
PY
cd /out
mkdir provider && cd provider
cc plugin_name="Greeting Provider" kind=provider >/dev/null
python - <<PY
import json, pathlib
root = pathlib.Path("greeting-provider")
manifest = json.loads((root / "plugin.json").read_text())
assert manifest["category"] == "shared-capability-service", manifest["category"]
assert manifest["capabilities"]["provided"][0]["id"] == "org.example.greeting-provider.greetings"
assert manifest["capabilities"]["provided"][0]["route"] == manifest["registrations"]["routes"][0]["id"]
assert manifest["settings"] == [], "a plugin without settings declares an empty list"
assert "frontend" not in manifest and "typescript" not in manifest["sdks"]
for gone in ("web", "web.Dockerfile", ".claude/skills/frontend-view"):
    assert not (root / gone).exists(), gone
assert "| npm |" not in (root / "THIRD_PARTY_LICENSES.md").read_text()
assert "provider" in (root / "AGENTS.md").read_text()
leftovers = [str(path) for path in root.rglob("*") if path.is_file() and "cookiecutter." in path.read_text(errors="ignore")]
assert not leftovers, leftovers
print("PASS the provider option renders a capability provider without a frontend")
PY
cd /out
mkdir services && cd services
cc plugin_name="Mail Records" example=provides-service >/dev/null
cc plugin_name="Mail Records Provider" kind=provider example=provides-service >/dev/null
cc plugin_name="Test Sender" example=uses-service >/dev/null
python - <<PY
import json, pathlib
contract = "contracts/fp.mail.receiver-1.0.0.openapi.json"
provided = {"provides-service": ("mail_receiver.py", "0002_mail_receiver.sql", "Records.svelte"),
            "uses-service": ("outbox.py", "0002_outbox.sql", "Outbox.svelte")}
def files(root, example):
    module, migration, view = provided[example]
    return [root / "backend/src/fp_plugin_api" / module, root / "backend/tests" / ("test_" + module),
            root / "backend/migrations" / migration] + ([root / "web/src" / view] if (root / "web").exists() else [])
for name, example in (("mail-records", "provides-service"), ("mail-records-provider", "provides-service"),
                      ("test-sender", "uses-service"), ("../hello-world", "none"),
                      ("../provider/greeting-provider", "none")):
    root = pathlib.Path(name)
    manifest = json.loads((root / "plugin.json").read_text())
    json.loads((root / "api.openapi.json").read_text())
    offered = [item for item in manifest["capabilities"]["provided"] if "interface" in item]
    own = [item["contract"]["path"] for item in manifest["capabilities"]["provided"] if "interface" not in item]
    assert own == (["/greetings.openapi.json"] if "provider" in name else []), (name, own)
    assert all(list(json.loads((root / path[1:]).read_text())["paths"]) == ["/greeting"] for path in own), name
    used = manifest["capabilities"]["consumed"]
    routes = {route["id"]: route for route in manifest["registrations"]["routes"]}
    assert [item["interface"] for item in offered] == (["fp.mail.receiver"] if example == "provides-service" else [])
    assert all(routes[item["route"]]["contract"]["path"] == item["contract"]["path"] == "/" + contract for item in offered)
    assert [(item["id"], item["providers"], item["optional"]) for item in used] == (
        [("fp.mail.receiver", "many", True)] if example == "uses-service" else [])
    assert (root / contract).exists() == (root / "tests/services.py").exists() == (example != "none"), name
    kit = [root / "contracts/conformance/mail_receiver.py", root / "tests/receiver_conformance.py"]
    assert [path.exists() for path in kit] == [example == "provides-service"] * 2, name
    assert kit[0].parent.exists() == (example == "provides-service"), name
    assert (root / "backend/src/fp_plugin_api/services.py").exists() == (example != "none"), name
    for other in provided:
        assert all(path.exists() == (other == example) for path in files(root, other)), (name, other)
    leftovers = [str(path) for path in root.rglob("*") if path.is_file() and "cookiecutter." in path.read_text(errors="ignore")]
    assert not leftovers, leftovers
print("PASS each example for services renders its own parts only, and example=none renders none")
PY
cd /out
for answers in "plugin_slug=Bad_Slug" "publisher=example" "plugin_slug=1abc" "github_owner=bad/owner" \
               "plugin_id=org.other.hello-world" "kind=library" "example=other" "kind=provider example=uses-service"; do
    mkdir -p /tmp/refused && cd /tmp/refused
    if cc $answers >/dev/null 2>&1; then echo "FAIL accepted invalid answer: $answers"; exit 1; fi
    cd /out
done
echo "PASS invalid identifiers are refused before generation"
rm -rf /out/awkward
'
echo "Default project: $out/hello-world"
echo "Provider project: $out/provider/greeting-provider"
echo "Projects with an example for services: $out/services/{mail-records,mail-records-provider,test-sender}"
