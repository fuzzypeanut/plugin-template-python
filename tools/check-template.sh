#!/usr/bin/env bash
# Template self-check: generate projects with default and awkward answers and the provider option, confirm
# invalid answers are refused, and confirm nothing was left unrendered. Runs cookiecutter in the pinned Python container.
# Usage: bash tools/check-template.sh [OUTPUT_DIR]   (OUTPUT_DIR receives the default project for further tests)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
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
for answers in "plugin_slug=Bad_Slug" "publisher=example" "plugin_slug=1abc" "github_owner=bad/owner" \
               "plugin_id=org.other.hello-world" "kind=library"; do
    mkdir -p /tmp/refused && cd /tmp/refused
    if cc $answers >/dev/null 2>&1; then echo "FAIL accepted invalid answer: $answers"; exit 1; fi
    cd /out
done
echo "PASS invalid identifiers are refused before generation"
rm -rf /out/awkward
'
echo "Default project: $out/hello-world"
echo "Provider project: $out/provider/greeting-provider"
