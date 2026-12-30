#!/bin/sh
# TEST FIXTURES ONLY. Generates a throwaway CA, TLS certificates, a readiness key, database passwords
# and application.json for one service-test run. Never reuse any of it in a deployment.
# Runs as root in the pinned Python container; output files belong to uid 999 (the workload user).
set -eu
out=/fixtures
cd "$out"
san() {
    printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=%s\n' "$1"
    printf 'subjectAltName=DNS:%s\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n' "$2"
}
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 1 -subj '/CN=Test fixture CA' \
    -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' \
    -keyout ca.key -out ca.crt 2>/dev/null
issue() { # name host usage
    openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$2" -keyout "$1.key" -out "$1.csr" 2>/dev/null
    san "$3" "$2" >"$1.ext"
    openssl x509 -req -in "$1.csr" -CA ca.crt -CAkey ca.key -days 1 -extfile "$1.ext" -out "$1.crt" 2>/dev/null
    rm "$1.csr" "$1.ext"
}
issue postgres postgres serverAuth
issue plugin plugin serverAuth
issue authorization authorization serverAuth
issue gateway gateway serverAuth
issue client test-client clientAuth
openssl genpkey -algorithm ed25519 -outform DER -out readiness.pk8
openssl pkey -inform DER -in readiness.pk8 -pubout -out readiness.pub
password() { openssl rand -hex 24; }
password >migration-password
password >runtime-password
identity="fp.workload.$(printf 'test-fixture' | sha256sum | cut -d' ' -f1)"
printf 'postgres://fp_plugin_m:%s@postgres:5432/fp_plugin?sslrootcert=/fixtures/ca.crt\n' \
    "$(cat migration-password)" >migration-url
# The workload credential bundle, mounted read-only at /run/fp/workload.
mkdir workload
cp plugin.crt workload/tls.crt
cp plugin.key workload/tls.key
cp ca.crt workload/gateway-ca.crt
cp readiness.pk8 workload/readiness.pk8
# The controller adds the services entry only for a plugin that provides or uses an interface.
services=
if [ "${FIXTURE_SERVICES:-0}" = 1 ]; then services=',"services":{"origin":"https://gateway:8445"}'; fi
printf '{"databaseUrl":"postgres://fp_plugin_r:%s@postgres:5432/fp_plugin","authorizationOrigin":"https://authorization:8443/","workloadIdentity":"%s"%s}\n' \
    "$(cat runtime-password)" "$identity" "$services" >workload/application.json
printf '%s\n' "$identity" >workload-identity
rm ca.key
chown -R 999:999 "$out"
chmod -R go-rwx "$out"
