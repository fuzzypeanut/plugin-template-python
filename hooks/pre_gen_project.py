"""Reject answers the FuzzyPeanut Registry would refuse at admission, before anything is generated."""
import re
import sys

# Patterns from the plugin manifest 1.0.0 schema (contracts/plugin-manifest.schema.json, $defs id and key).
ID = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)+")
KEY = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")

answers = {
    "plugin_name": "{{ cookiecutter.plugin_name }}",
    "plugin_slug": "{{ cookiecutter.plugin_slug }}",
    "publisher": "{{ cookiecutter.publisher }}",
    "plugin_id": "{{ cookiecutter.plugin_id }}",
    "github_owner": "{{ cookiecutter.github_owner }}",
}
errors = []
if not 1 <= len(answers["plugin_name"]) <= 100:
    errors.append("plugin_name must be 1 to 100 characters.")
if not (KEY.fullmatch(answers["plugin_slug"]) and len(answers["plugin_slug"]) <= 63):
    errors.append("plugin_slug must be lowercase letters, digits and single hyphens, start with a letter, "
                  "and be at most 63 characters (for example 'hello-world').")
if not ID.fullmatch(answers["publisher"]):
    errors.append("publisher must be a reverse-DNS namespace you control, such as 'com.example' or 'io.github.yourname'.")
if answers["plugin_id"] != answers["publisher"] + "." + answers["plugin_slug"]:
    errors.append("plugin_id must be '<publisher>.<plugin_slug>': the Registry requires the plugin ID beneath "
                  "its publisher namespace.")
# The longest owned identifier is the permission "<plugin_id>.use", for a provider the capability
# "<plugin_id>.greetings", and with the example of a provided service the capability "<plugin_id>.mail-receiver";
# identifiers are limited to 128 characters.
suffix = (".mail-receiver" if "{{ cookiecutter.example }}" == "provides-service"
          else ".greetings" if "{{ cookiecutter.kind }}" == "provider" else ".use")
if not (ID.fullmatch(answers["plugin_id"]) and len(answers["plugin_id"]) + len(suffix) <= 128):
    errors.append("plugin_id must match the manifest ID pattern and leave room for '" + suffix + "' within 128 characters.")
if "{{ cookiecutter.kind }}" not in ("application", "provider"):
    errors.append("kind must be application or provider.")
if "{{ cookiecutter.example }}" not in ("none", "provides-service", "uses-service"):
    errors.append("example must be none, provides-service or uses-service.")
if "{{ cookiecutter.example }}" == "uses-service" and "{{ cookiecutter.kind }}" == "provider":
    errors.append("example=uses-service needs a page where an administrator chooses the other application: "
                  "use kind=application.")
if not OWNER.fullmatch(answers["github_owner"]):
    errors.append("github_owner must be a GitHub user or organization name.")
if errors:
    print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
    sys.exit(1)
