"""Validate a manifest against the vendored plugin manifest 1.0.0 schema and the namespace rules
the Registry applies at admission. Structural only: the Registry also checks signatures, digests,
grants and routes against live state."""
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator


def no_duplicates(pairs):
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError(f"duplicate object members: {keys}")
    return dict(pairs)


schema = json.load(open(sys.argv[1], encoding="utf-8"))
manifest = json.load(open(sys.argv[2], encoding="utf-8"), object_pairs_hook=no_duplicates)
errors = sorted(Draft202012Validator(schema).iter_errors(manifest), key=lambda error: list(error.path))
for error in errors:
    print(f"ERROR {'/'.join(map(str, error.path)) or '(root)'}: {error.message}")
plugin = manifest.get("id", "")
problems = []
if not plugin.startswith(manifest.get("publisher", "") + "."):
    problems.append("plugin ID must be beneath the publisher namespace")
owned = [item["id"] for item in manifest.get("permissions", {}).get("definitions", [])]
owned += [item["id"] for item in manifest.get("capabilities", {}).get("provided", [])]
settings = [item["id"] for item in manifest.get("settings", [])]
owned += settings
problems += [f"{name} must be beneath {plugin}." for name in owned if not name.startswith(plugin + ".")]
problems += [f"setting {name} is declared more than once" for name in sorted(set(settings)) if settings.count(name) > 1]
for route in manifest.get("registrations", {}).get("routes", []):
    if route["prefix"] != f"/api/v1/plugins/{plugin}" and not route["prefix"].startswith(f"/api/v1/plugins/{plugin}/"):
        problems.append(f"route {route['id']} must be under /api/v1/plugins/{plugin}")
for capability in manifest.get("capabilities", {}).get("provided", []):
    contract = Path(sys.argv[2]).parent / capability["contract"]["path"].lstrip("/")
    if not contract.is_file():
        problems.append(f"the contract of {capability['id']} is not beside the manifest")
        continue
    try:
        paths = json.loads(contract.read_bytes())["paths"]
    except (ValueError, KeyError, TypeError):
        paths = None
    if not paths or not isinstance(paths, dict):
        problems.append(f"the contract of {capability['id']} must be an OpenAPI file in JSON that has paths")
    elif any(path.startswith("/api/") for path in paths):
        # The platform reads each path as one below the offered route. A full address can never be called.
        problems.append(f"the contract of {capability['id']} must name its paths below the offered route")
for problem in problems:
    print("ERROR", problem)
if errors or problems:
    sys.exit(1)
print(f"PASS {sys.argv[2]} matches the plugin manifest schema and namespace rules")
