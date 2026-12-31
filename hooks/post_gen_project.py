"""Install the chosen license, drop the frontend from a provider and the examples that were not chosen, and print the
next steps."""
from pathlib import Path
import shutil

licenses = Path(".licenses")
choice = "{{ cookiecutter.license }}"
shutil.move(licenses / choice, "LICENSE")
shutil.rmtree(licenses)

# A capability provider serves a versioned API to other plugins and has no user interface of its own.
if "{{ cookiecutter.kind }}" == "provider":
    shutil.rmtree("web")
    Path("web.Dockerfile").unlink()
    shutil.rmtree(".claude/skills/frontend-view")
    inventory = Path("THIRD_PARTY_LICENSES.md")
    inventory.write_text("".join(line for line in inventory.read_text().splitlines(keepends=True)
                                 if not line.startswith("| npm |")))
else:
    Path("greetings.openapi.json").unlink()

# Files of the examples for services between plugins. `example=none` keeps none of them.
EXAMPLES = {
    "provides-service": ["backend/src/fp_plugin_api/mail_receiver.py", "backend/migrations/0002_mail_receiver.sql",
                         "backend/tests/test_mail_receiver.py", "web/src/Records.svelte",
                         "contracts/conformance/mail_receiver.py", "tests/receiver_conformance.py"],
    "uses-service": ["backend/src/fp_plugin_api/outbox.py", "backend/migrations/0002_outbox.sql",
                     "backend/tests/test_outbox.py", "web/src/Outbox.svelte"],
}
SHARED = ["backend/src/fp_plugin_api/services.py", "contracts/fp.mail.receiver-1.0.0.openapi.json",
          "tests/services.py"]
chosen = "{{ cookiecutter.example }}"
unused = [path for example, paths in EXAMPLES.items() if example != chosen for path in paths]
if chosen == "none":
    unused += SHARED
for path in unused:
    Path(path).unlink(missing_ok="{{ cookiecutter.kind }}" == "provider" and path.startswith("web/"))
if chosen != "provides-service":
    Path("contracts/conformance").rmdir()

print("""
Created {{ cookiecutter.plugin_id }} ({{ cookiecutter.kind }}) in ./{{ cookiecutter.plugin_slug }}

Next steps:
  cd {{ cookiecutter.plugin_slug }}
  git init -b main && git add . && git commit -s -m "Create {{ cookiecutter.plugin_name }} from the FuzzyPeanut plugin template"
  bash tests/run.sh          # unit and service tests, all in containers
  bash tests/compat.sh       # compatibility with the platform pinned in compat/suite.json

Read AGENTS.md before changing anything. Coding agents load it automatically.
""")
