#!/usr/bin/env bash
# TEST ONLY: build the signed test receiver of the platform's PRD 0099 from this template (example=provides-service),
# with faults that a test chooses at run time. See README.md beside this file.
#
# Usage: bash test-receiver/build.sh --out DIR [--plugin-id ID] [--name NAME] [--prefix PREFIX] [--registry HOST/PATH]
#                                    [--sdk-repository PATH] [--keys DIR] [--submission FILE] [--source-only]
#   --out             a new or empty directory. Gets project/, package/, keys/ and receiver.json.
#   --plugin-id       default org.example.projectthingy-test. Use another one for a second receiver.
#   --name            default "ProjectThingy Test"
#   --prefix          for the names of the images, default fp-test-receiver
#   --registry        push the image to HOST/PATH/<prefix>-<slug> and bind the digest that the registry reports. Without
#                     it nothing is pushed, and the local image ID stands in for a digest.
#   --sdk-repository  a local clone of the platform that has the pinned SDK commit, while that commit is not on GitHub
#   --keys            the keys/ directory of an earlier run: sign with the same key pair. Two receivers of one publisher
#                     need this, because a publisher's key ID stands for one key.
#   --submission      the contract file of a mail application's submission capability, so that the receiver can also send.
#                     The manifest then uses that capability. Without it only receiving works.
#   --source-only     only make project/, for its own tests (bash DIR/project/tests/run.sh)
# It removes nothing that it did not create, and starts only containers that end by themselves.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
python=python@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
out='' plugin=org.example.projectthingy-test name='ProjectThingy Test' prefix=fp-test-receiver registry='' sdk='' keys='' submission='' source=0
while (($#)); do
    case $1 in
        --out) out=$2 ;; --plugin-id) plugin=$2 ;; --name) name=$2 ;; --prefix) prefix=$2 ;;
        --registry) registry=$2 ;; --sdk-repository) sdk=$2 ;; --keys) keys=$2 ;; --submission) submission=$2 ;;
        --source-only) source=1; shift; continue ;;
        *) echo "ERROR: unknown argument $1" >&2; exit 2 ;;
    esac
    shift 2
done
[[ -n "$out" ]] || { echo 'ERROR: --out is required' >&2; exit 2; }
[[ "$prefix" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || { echo 'ERROR: --prefix must be lowercase letters, digits and hyphens' >&2; exit 2; }
[[ "$plugin" == *.*.* ]] || { echo 'ERROR: --plugin-id needs a publisher and a name' >&2; exit 2; }
mkdir -p "$out"
out=$(cd "$out" && pwd)
[[ -z "$(ls -A "$out")" ]] || { echo "ERROR: $out is not empty" >&2; exit 2; }
[[ -z "$keys" ]] || keys=$(cd "$keys" && pwd)
[[ -z "$submission" ]] || submission=$(realpath -e "$submission")
slug=${plugin##*.} publisher=${plugin%.*}
image=$prefix-$slug
# The platform runs only images of a registry with a dot in its name. Docker finds a local image under docker.io.
repository=${registry:-docker.io}/$image
as_me=(--rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1)

docker run "${as_me[@]}" -v "$here/..:/template:ro" -v "$out:/out" -w /out "$python" sh -ec '
    pip install -q --disable-pip-version-check --target /tmp/cc cookiecutter==2.6.0
    PYTHONPATH=/tmp/cc python -m cookiecutter --no-input /template example=provides-service "$@" >/dev/null
' sh plugin_name="$name" plugin_slug="$slug" publisher="$publisher" \
    description="TEST ONLY: receives email for tests, with faults on request"
mv "$out/$slug" "$out/project"
docker run "${as_me[@]}" --network none -v "$here:/receiver:ro" -v "$out/project:/project" \
    ${submission:+-v "$submission:/submission.json:ro"} "$python" \
    python /receiver/overlay.py /project "$repository" ${submission:+/submission.json}
if [[ -n "$sdk" ]]; then
    commit=$(sed -n 's/.*rev = "\([0-9a-f]\{40\}\)".*/\1/p' "$out/project/backend/pyproject.toml")
    git init -q --bare "$out/project/sdk.git"
    git -C "$out/project/sdk.git" fetch -q --depth 1 "file://$(cd "$sdk" && pwd)" "$commit:refs/heads/pin"
    git -C "$out/project/sdk.git" config uploadpack.allowAnySHA1InWant true
    # The lockfile stays as it is: uv still checks the pinned commit.
    sed -i 's|^WORKDIR /app$|COPY sdk.git /sdk.git\nRUN git config --global --add safe.directory "*" \&\& git config --global url.file:///sdk.git.insteadOf https://github.com/fuzzypeanut/fuzzypeanut\nWORKDIR /app|' \
        "$out/project/Dockerfile"
    grep -q '^COPY sdk.git' "$out/project/Dockerfile"
fi
((source)) && { echo "$out/project"; exit 0; }

mkdir "$out/keys" "$out/web"
[[ -z "$keys" ]] || cp -p "$keys/publisher.key" "$keys/publisher.pub" "$out/keys/"
cd "$out/project"
docker build -q -t "$image:test" -f Dockerfile . >/dev/null
docker build -q -t "$image-web:test" -f web.Dockerfile . >/dev/null
container=$(docker create "$image-web:test" /none)
docker cp "$container:/dist/main.js" "$out/web/main.js" >/dev/null
docker rm "$container" >/dev/null
digest=$(docker image inspect --format '{{.Id}}' "$image:test")
if [[ -n "$registry" ]]; then
    docker tag "$image:test" "$repository:test"
    docker push -q "$repository:test" >/dev/null
    digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$repository:test" |
        sed -n "s|^$repository@||p" | head -1)
fi
tool() {
    docker run "${as_me[@]}" --network none -v "$out:$out" -w "$out/project" "$python" python tools/package.py "$@"
}
{
    [[ -n "$keys" ]] || tool keygen --key "$out/keys/publisher.key" --public-key "$out/keys/publisher.pub"
    tool package --image "$repository@$digest" --frontend "$out/web/main.js" --version 0.1.0-test.1 \
        --key "$out/keys/publisher.key" --out "$out/package"
    tool verify --package "$out/package" --public-key "$out/keys/publisher.pub"
} >&2
docker run -i "${as_me[@]}" --network none -v "$out:$out" "$python" python - "$out" "$image" <<'PY'
import base64, json, subprocess, sys
out, image = sys.argv[1:]
manifest = json.load(open(out + "/package/manifest.json"))
offer = next(item for item in manifest["capabilities"]["provided"] if item.get("interface") == "fp.mail.receiver")
raw = subprocess.run(["openssl", "pkey", "-pubin", "-in", out + "/keys/publisher.pub", "-outform", "DER"],
                     check=True, capture_output=True).stdout[-32:]
service = manifest["services"][0]["image"]
value = {
    "testOnly": True, "pluginId": manifest["id"], "name": manifest["name"], "version": manifest["version"],
    "package": out + "/package", "project": out + "/project",
    "image": {"tag": image + ":test", "reference": service["repository"] + "@" + service["digest"]},
    "webImage": {"tag": image + "-web:test"},
    "publisher": {"namespace": manifest["publisher"], "keyId": manifest["integrity"]["keyId"],
                  "publicKey": base64.urlsafe_b64encode(raw).decode().rstrip("="), "file": out + "/keys/publisher.pub"},
    "interface": {"id": offer["interface"], "version": offer["version"], "capabilityId": offer["id"],
                  "route": offer["route"], "contractDigest": offer["contract"]["digest"]},
    "destinations": ["engineering", "support"],
    "uses": [item["id"] for item in manifest["capabilities"]["consumed"]],
    "permissions": [item["id"] for item in manifest["permissions"]["definitions"]],
}
text = json.dumps(value, indent=2) + "\n"
open(out + "/receiver.json", "w").write(text)
print(text, end="")
PY
[[ -s "$out/receiver.json" ]] || { echo "ERROR: receiver.json was not written" >&2; exit 1; }
