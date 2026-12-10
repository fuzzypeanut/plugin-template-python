#!/usr/bin/env bash
# Run uv in the pinned container, inside backend/. git is installed because uv fetches the FuzzyPeanut SDK
# from the platform repository. The virtual environment and caches stay inside the container. Examples:
#   bash tools/uv.sh add some-package==1.2.3       # add an exactly pinned dependency and update uv.lock
#   bash tools/uv.sh lock                          # refresh uv.lock after editing pyproject.toml
#   bash tools/uv.sh run pytest -q                 # run the unit tests
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
uv=ghcr.io/astral-sh/uv@sha256:985526cf2c514df2d1c7ad2d4bd795f5042f27c79fc97177d39c387cb36db78d
exec docker run --rm -v "$PWD/backend:/src" -w /src -e HOME=/tmp -e UV_PROJECT_ENVIRONMENT=/tmp/venv \
    -e UV_PYTHON_INSTALL_DIR=/tmp/python -e UV_PYTHON_PREFERENCE=only-managed -e OWNER="$(id -u):$(id -g)" \
    "$uv" sh -ec '
apt-get update -qq && apt-get install -y -qq --no-install-recommends git=1:2.47.3-0+deb13u1 \
    ca-certificates=20250419+deb13u1 >/dev/null
status=0
uv "$@" || status=$?
find /src -name __pycache__ -prune -exec rm -rf {} + ; rm -rf /src/.pytest_cache /src/.ruff_cache
chown -R "$OWNER" /src
exit "$status"' uv "$@"
