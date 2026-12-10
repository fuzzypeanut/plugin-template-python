"""Install the chosen license and print the next steps."""
from pathlib import Path
import shutil

licenses = Path(".licenses")
choice = "{{ cookiecutter.license }}"
shutil.move(licenses / choice, "LICENSE")
shutil.rmtree(licenses)

print("""
Created {{ cookiecutter.plugin_id }} in ./{{ cookiecutter.plugin_slug }}

Next steps:
  cd {{ cookiecutter.plugin_slug }}
  git init -b main && git add . && git commit -s -m "Create {{ cookiecutter.plugin_name }} from the FuzzyPeanut plugin template"
  bash tests/run.sh          # unit and service tests, all in containers

Read AGENTS.md before changing anything. Coding agents load it automatically.
""")
