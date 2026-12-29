#!/usr/bin/env bash
# Regenerate THIRD_PARTY_LICENSES.md and enforce the license policy. Builds the backend's build stage and runs
# Python in pinned containers. Downloads Python packages and the pinned base images; sends nothing else.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
base=$(sed -n 's/^FROM \(gcr\.io\/distroless\/[^ ]*\) AS runtime$/\1/p' Dockerfile)
image="fp-plugin-licenses-$$:build"
work=$(mktemp -d)
trap 'docker image rm --no-prune "$image" >/dev/null 2>&1 || true; docker run --rm --network none -v "$work:/work" --entrypoint sh "$python" -c "rm -rf /work/*"; rm -rf "$work"' EXIT
chmod 777 "$work"
# Shipped Python packages: exactly what `uv sync --no-dev` installed into the image's virtual environment.
# Also confirms the bundled interpreter libraries still match tools/runtime-licenses.txt.
docker build -q --target build -t "$image" -f Dockerfile . >/dev/null
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$work:/work" -v "$PWD/tools:/tools:ro" \
    --entrypoint /app/.venv/bin/python "$image" -I -c '
import decimal, importlib.metadata as metadata, json, platform, pyexpat, re, sqlite3, ssl, zlib
CLASSIFIERS = {"MIT License": "MIT", "BSD License": "BSD-3-Clause", "Apache Software License": "Apache-2.0"}
rows = []
for dist in metadata.distributions():
    name = dist.metadata["Name"]
    if name == "fp-plugin-api":
        continue
    license = dist.metadata.get("License-Expression") or ""
    if not license:
        found = [c.split(" :: ")[-1] for c in dist.metadata.get_all("Classifier") or [] if c.startswith("License ::")]
        license = " OR ".join(CLASSIFIERS.get(c, c) for c in found)
    rows.append({"ecosystem": "pypi", "name": name, "version": dist.version, "license": license})
json.dump(sorted(rows, key=lambda row: row["name"].lower()), open("/work/shipped.json", "w"))
table = open("/tools/runtime-licenses.txt").read()
detected = {"cpython": platform.python_version(), "openssl (in cpython)": ssl.OPENSSL_VERSION.split()[1],
            "sqlite (in cpython)": sqlite3.sqlite_version, "expat (in cpython)": pyexpat.EXPAT_VERSION.split("_")[1],
            "mpdecimal (in cpython)": decimal.__libmpdec_version__, "zlib (in cpython)": zlib.ZLIB_RUNTIME_VERSION}
for name, version in detected.items():
    if not re.search(r"^runtime \| " + re.escape(name) + r" \| " + re.escape(version) + r" \|", table, re.MULTILINE):
        raise SystemExit(f"ERROR tools/runtime-licenses.txt: the interpreter has {name} {version}; review that row")
'
# Debian packages present in the runtime base image.
docker pull -q "$base" >/dev/null
container=$(docker create "$base" /none)
docker cp "$container:/var/lib/dpkg/status.d" "$work/status.d" >/dev/null
docker rm "$container" >/dev/null
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/src" -v "$work:/work:ro" "$python" \
    python -B /src/tools/licenses.py /work/shipped.json /work/status.d
