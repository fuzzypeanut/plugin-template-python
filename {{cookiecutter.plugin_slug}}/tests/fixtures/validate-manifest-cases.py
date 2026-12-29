"""Check that validate-manifest.py refuses the settings declarations that the Registry refuses.
Usage: validate-manifest-cases.py SCHEMA MANIFEST"""
import json
import pathlib
import subprocess
import sys
import tempfile

validator = pathlib.Path(__file__).with_name("validate-manifest.py")
manifest = json.load(open(sys.argv[2], encoding="utf-8"))


def setting(name):
    return {"id": name, "title": "Example", "description": "Example setting.", "type": "boolean", "levels": ["personal"]}


own = manifest["id"] + ".example"
for name, settings, refusal in (
    ("a setting beneath the plugin ID", [setting(own)], None),
    ("a setting outside the plugin's namespace", [setting("com.example-other.example")], "must be beneath"),
    ("a setting declared twice", [setting(own), {**setting(own), "title": "Other"}], "is declared more than once"),
):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as variant:
        json.dump({**manifest, "settings": settings}, variant)
        variant.flush()
        result = subprocess.run([sys.executable, "-B", validator, sys.argv[1], variant.name], capture_output=True, text=True)
    errors = [line for line in result.stdout.splitlines() if line.startswith("ERROR")]
    if refusal is None:
        assert result.returncode == 0, (name, result.stdout, result.stderr)
    else:
        assert result.returncode == 1 and len(errors) == 1 and refusal in errors[0], (name, result.stdout, result.stderr)
print("PASS a setting outside the plugin's namespace, or declared twice, is refused")
