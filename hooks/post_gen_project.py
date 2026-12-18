"""Install the chosen license, drop the frontend from a provider, and print the next steps."""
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

print("""
Created {{ cookiecutter.plugin_id }} ({{ cookiecutter.kind }}) in ./{{ cookiecutter.plugin_slug }}

Next steps:
  cd {{ cookiecutter.plugin_slug }}
  git init -b main && git add . && git commit -s -m "Create {{ cookiecutter.plugin_name }} from the FuzzyPeanut plugin template"
  bash tests/run.sh          # unit and service tests, all in containers
  bash tests/compat.sh       # compatibility with the platform pinned in compat/suite.json

Read AGENTS.md before changing anything. Coding agents load it automatically.
""")
