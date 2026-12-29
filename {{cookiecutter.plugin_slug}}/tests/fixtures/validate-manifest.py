"""Validate a manifest against the vendored plugin manifest 1.0.0 schema and the namespace rules
the Registry applies at admission. Structural only: the Registry also checks signatures, digests,
grants and routes against live state."""
import json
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
for problem in problems:
    print("ERROR", problem)
if errors or problems:
    sys.exit(1)
print(f"PASS {sys.argv[2]} matches the plugin manifest schema and namespace rules")
