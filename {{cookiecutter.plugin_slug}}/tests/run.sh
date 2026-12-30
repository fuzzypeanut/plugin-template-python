#!/usr/bin/env bash
# Unit, image, service and package tests for {{ cookiecutter.plugin_id }}.
# Everything runs in pinned containers: the host needs only Docker, bash and git.
# Each run creates uniquely named containers, a network and images, and removes only those.
# If Docker reports "all predefined address pools have been fully subnetted", set FP_TEST_SUBNET to a
# free private range (for example FP_TEST_SUBNET=198.18.250.0/28) instead of deleting other networks.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
plugin_id="{{ cookiecutter.plugin_id }}"
python=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
postgres=postgres@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328

run=$(mktemp -d "${TMPDIR:-/tmp}/fp-plugin-test.XXXXXXXX")
chmod 755 "$run"
project="fp-plugin-test-$(basename "$run" | cut -d. -f2 | tr '[:upper:]' '[:lower:]')"
api="$project-api:test"
web="$project-web:test"
cleanup() {
    status=$?
    if [[ $status -ne 0 ]]; then
        for name in plugin authorization; do
            echo "--- logs: $name"; docker logs "$project-$name" 2>&1 | tail -40 || true
        done
    fi
    docker rm -f "$project-plugin" "$project-authorization" "$project-postgres" >/dev/null 2>&1 || true
    docker network rm "$project" >/dev/null 2>&1 || true
    docker image rm --no-prune "$api" "$web" >/dev/null 2>&1 || true
    docker run --rm --network none -v "$run:/work" --entrypoint sh "$python" -c 'rm -rf /work/* /work/.[!.]*' || true
    rmdir "$run" 2>/dev/null || true
    exit "$status"
}
trap cleanup EXIT
step() { printf '\n== %s\n' "$*"; }

step "Installer output"
bash tests/withhold-test.sh

step "License texts"
docker run --rm --network none -v "$PWD:/src:ro" "$python" python -B /src/tests/notices_test.py

step "Unit tests"
docker build --target test -q -f Dockerfile . >/dev/null
echo "PASS pytest and ruff"

step "Images"
docker build -q -t "$api" -f Dockerfile . >/dev/null
frontend=()
if [[ -f web.Dockerfile ]]; then
    docker build -q -t "$web" -f web.Dockerfile . >/dev/null
    mkdir -p "$run/dist"
    container=$(docker create "$web" /none)
    docker cp "$container:/dist/main.js" "$run/dist/main.js" >/dev/null
    docker rm "$container" >/dev/null
    frontend=(--frontend "$run/dist/main.js")
    echo "PASS backend and frontend images built; frontend type-checked"
else
    echo "PASS backend image built (a provider has no frontend)"
fi

step "Service test fixtures"
mkdir "$run/fixtures"
docker run --rm --network none{% if cookiecutter.example != "none" %} -e FIXTURE_SERVICES=1{% endif %} -v "$run/fixtures:/fixtures" -v "$PWD/tests/fixtures:/tests:ro" \
    --entrypoint sh "$python" /tests/make-fixtures.sh
docker network create ${FP_TEST_SUBNET:+--subnet "$FP_TEST_SUBNET"} "$project" >/dev/null
docker run -d --name "$project-postgres" --network "$project" --network-alias postgres \
    -e POSTGRES_PASSWORD="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')" \
    -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests/fixtures:/tests:ro" "$postgres" \
    -c ssl=on -c ssl_cert_file=/fixtures/postgres.crt -c ssl_key_file=/fixtures/postgres.key >/dev/null
for _ in $(seq 60); do
    docker exec "$project-postgres" pg_isready -q -h 127.0.0.1 -U postgres && break
    sleep 1
done
docker exec -e PGUSER=postgres "$project-postgres" \
    sh /tests/provision-db.sh plugin /fixtures/migration-password /fixtures/runtime-password application >/dev/null
echo "PASS PostgreSQL provisioned with separate migration and runtime roles, as the platform does"
docker run -d --name "$project-authorization" --network "$project" --network-alias authorization{% if cookiecutter.example != "none" %} --network-alias gateway{% endif %} --user 999:999 \
    -e FIXTURE_PLUGIN_ID="$plugin_id"{% if cookiecutter.example != "none" %} -e FIXTURE_SERVICES=1{% endif %}{% if cookiecutter.example == "provides-service" %} -e FIXTURE_ROUTES=api:use,mail-receiver:use{% endif %} -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests/fixtures:/tests:ro" \
    "$python" python -B /tests/authorization.py >/dev/null

step "Migrations"
docker run --rm --network "$project" -v "$run/fixtures:/fixtures:ro" -e FP_DATABASE_URL_FILE=/fixtures/migration-url \
    "$api" migrate
echo "PASS migrations applied with the migration role"
# The server certificate names "postgres"; reaching the same server by IP address must fail verification.
mkdir "$run/wrong-host"
address=$(docker exec "$project-postgres" hostname -i | cut -d' ' -f1)
docker run --rm --network none -v "$run/fixtures:/fixtures:ro" -v "$run/wrong-host:/out" --entrypoint sh "$python" -c \
    "sed 's/@postgres:/@$address:/' /fixtures/migration-url >/out/url && chown -R 999:999 /out"
if refusal=$(docker run --rm --network "$project" -v "$run/fixtures:/fixtures:ro" -v "$run/wrong-host:/wrong-host:ro" \
    -e FP_DATABASE_URL_FILE=/wrong-host/url "$api" migrate 2>&1); then
    echo "FAIL the database connection accepted a certificate for another host name"; exit 1
fi
echo "PASS the database connection verifies the server certificate's host name ($(tail -1 <<<"$refusal" | cut -c1-120))"

step "Service test"
docker run -d --name "$project-plugin" --network "$project" --network-alias plugin --read-only --cap-drop ALL \
    --security-opt no-new-privileges -v "$run/fixtures/workload:/run/fp/workload:ro" "$api" >/dev/null
service() {
    docker run --rm --network "$project" --user 999:999 -e FP_PLUGIN_ID="$plugin_id" \
        -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests:/tests:ro" "$python" python -B /tests/service.py "$@"
}
service transport readiness authorization greeting
docker restart "$project-plugin" >/dev/null
service persisted
runtime_sql() {
    docker exec -e PGPASSWORD="$(docker exec "$project-postgres" cat /fixtures/runtime-password)" "$project-postgres" \
        psql -X -q -v ON_ERROR_STOP=1 "host=127.0.0.1 user=fp_plugin_r dbname=fp_plugin sslmode=require" -c "$1" >/dev/null 2>&1
}
runtime_sql "SELECT count(*) FROM greeting"
for statement in "CREATE TABLE intruder (id int)" "DROP TABLE greeting"; do
    if runtime_sql "$statement"; then echo "FAIL the runtime role could run: $statement"; exit 1; fi
done
echo "PASS the runtime role can use data but cannot change the schema"
{% if cookiecutter.example != "none" %}
step "Calls between applications"
# These cases use the stand-in of tests/fixtures/authorization.py for the platform.
services() {
    docker run --rm --network "$project" --user 999:999 -e FP_PLUGIN_ID="$plugin_id" \
        -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests:/tests:ro" "$python" python -B /tests/services.py "$@"
}
{% if cookiecutter.example == "provides-service" -%}
services destinations deliveries refused
# A grant that ends while a delivery waits for the database must leave nothing behind.
# It waits at two locks, one after the other: a database connection may give up a single lock after five seconds.
runtime_sql "BEGIN; LOCK TABLE mail_delivery IN ACCESS EXCLUSIVE MODE; SELECT pg_sleep(4); COMMIT" &
first=$!
runtime_sql "BEGIN; LOCK TABLE mail_destination IN ACCESS EXCLUSIVE MODE; SELECT pg_sleep(8); COMMIT" &
second=$!
sleep 1
services withdrawn
wait "$first" "$second"
docker restart "$project-plugin" >/dev/null
services delivered
# The platform's own checks for a receiver. They ask for one restart by making the file "now".
mkdir -m 777 "$run/restart"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/src:ro" -v "$run:$run" "$python" \
    pip install -q --disable-pip-version-check --no-deps --require-hashes --target "$run/deps" -r /src/tests/fixtures/requirements.lock
while [[ -d "$run/restart" && ! -e "$run/restart/now" ]]; do sleep 1; done && [[ -d "$run/restart" ]] &&
    docker restart "$project-plugin" >/dev/null && rm "$run/restart/now" &
docker run --rm --network "$project" --user 999:999 -e FP_PLUGIN_ID="$plugin_id" -e PYTHONPATH=/deps \
    -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests:/tests:ro" -v "$PWD/contracts:/contracts:ro" -v "$run/deps:/deps:ro" \
    -v "$run/restart:/restart" "$python" python -B /tests/receiver_conformance.py
wait $!
{% else -%}
services outbox
docker restart "$project-plugin" >/dev/null
services sent
{% endif -%}
{% endif %}
step "Package"
keys="$run/keys"
mkdir "$keys"
tool() {
    docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/src:ro" -v "$run:$run" -w /src "$python" \
        python -B tools/package.py "$@"
}
tool keygen --key "$keys/publisher.key" --public-key "$keys/publisher.pub" >/dev/null
repository=$(docker run --rm --network none -v "$PWD:/src:ro" "$python" \
    python -c 'import json; print(json.load(open("/src/plugin.json"))["services"][0]["image"]["repository"])')
# TEST ONLY: the local image ID stands in for the registry digest a release push produces.
image_id=$(docker images --no-trunc -q "$api" | head -1)
tool package --image "$repository@$image_id" "${frontend[@]}" --version 0.1.0-test.1 \
    --key "$keys/publisher.key" --out "$run/package"
tool verify --package "$run/package" --public-key "$keys/publisher.pub"
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/src:ro" -v "$run:$run:ro" "$python" sh -ec "
    pip install -q --disable-pip-version-check --no-deps --require-hashes --target /tmp/deps -r /src/tests/fixtures/requirements.lock
    PYTHONPATH=/tmp/deps python -B /src/tests/fixtures/validate-manifest.py /src/contracts/plugin-manifest.schema.json $run/package/manifest.json
    PYTHONPATH=/tmp/deps python -B /src/tests/fixtures/validate-manifest-cases.py /src/contracts/plugin-manifest.schema.json $run/package/manifest.json"
# Tamper with one packaged file: the frontend module, or a provider's API contract.
tampered=$([[ -f "$run/package/main.js" ]] && echo main.js || echo api.openapi.json)
printf '\n' >>"$run/package/$tampered"
if tool verify --package "$run/package" --public-key "$keys/publisher.pub" 2>/dev/null; then
    echo "FAIL a tampered $tampered verified"; exit 1
fi
echo "PASS a tampered $tampered is rejected"

printf '\nAll tests passed.\n'
