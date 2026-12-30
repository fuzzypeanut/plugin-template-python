# {{ cookiecutter.plugin_name }}

{{ cookiecutter.description }}

{% if cookiecutter.kind == "provider" -%}
`{{ cookiecutter.plugin_id }}` is a [FuzzyPeanut](https://github.com/fuzzypeanut/fuzzypeanut) capability
provider with a Python backend. It serves the versioned `{{ cookiecutter.plugin_id }}.greetings` capability
to other plugins and has no user interface of its own. It was created from the
[FuzzyPeanut Python plugin template](https://github.com/fuzzypeanut/plugin-template-python) with the provider
option.
{%- else -%}
`{{ cookiecutter.plugin_id }}` is a [FuzzyPeanut](https://github.com/fuzzypeanut/fuzzypeanut) plugin with
a Python backend and a Svelte frontend module. It was created from the
[FuzzyPeanut Python plugin template](https://github.com/fuzzypeanut/plugin-template-python).
{%- endif %}

## Develop

You need Docker, bash and git. Everything else runs in pinned containers.

```bash
bash tests/run.sh        # unit tests, images, service test against real PostgreSQL, packaging and schema checks
bash tests/compat.sh     # compatibility with the platform pinned in compat/suite.json
```

Read [AGENTS.md](AGENTS.md) before changing code. It covers the platform contracts, security rules and
repository layout. Coding agents load it automatically (Claude Code through [CLAUDE.md](CLAUDE.md)), and
task guides live in [.claude/skills](.claude/skills).

## Settings example

Run `bash tests/compat.sh` to try [the settings example](backend/examples/settings.py) with the
platform SDK. It merges topics, applies a locked greeting and constrains a saved page size.
Remove the organization limit to see the original choice take effect again. The example
also checks a proposed write. Your service must authorize the request and load the right
member and organization before combining settings. It must itself refuse unknown setting IDs, wrong types and
invalid choices, and refuse a write under a lock with the SDK's `can_write_override`.

`plugin.json` declares `"settings": []` because the greeting has none. Declare each setting there when you add one
([AGENTS.md](AGENTS.md), section 8).

## Platform compatibility

CI qualifies every change against the platform pinned in [compat/suite.json](compat/suite.json), and a
weekly run qualifies against the latest platform. Every compatibility bug becomes a regression test under
`tests/compat/`, here and in every other repository involved. See [compat/README.md](compat/README.md).

## Protect `main`

Once the repository exists on GitHub, an administrator runs `bash tools/protect-main.sh OWNER/REPOSITORY`.
It requires pull requests and the DCO, public-history, test (both architectures), license, pinned compatibility,
release dry-run and install (both architectures) checks, enforced for administrators, and forbids force pushes and
deletion of `main`.

## Releasing

A release is a signed package plus a signed **source**: a static tree (`index.json` and `blobs/sha256/`) that
FuzzyPeanut installations add to install and upgrade this plugin from (platform contract
[sources v1](https://github.com/fuzzypeanut/fuzzypeanut/blob/main/contracts/sources/v1.md)). The image is
published to GHCR by digest for AMD64 and ARM64, with an SBOM and provenance attestation and its license notices
and Trivy report attached as referrers. The source tree is served by this repository's GitHub Pages. All steps
are in `tools/release.sh`; on every pull request the Release workflow runs them as a dry run with test-only
keys and a throwaway registry, then installs the result on the pinned platform (`tests/install.sh`).
The scan fails on any HIGH or CRITICAL finding except the owner-approved, expiring entries in
`tools/trivy-exceptions.txt`; the release refuses an entry without an `exp:` date or past it, and the log lists
every suppressed finding.

Once:

1. Create two keys: the publisher key, which signs packages, and the index key, which signs the source:
   `bash tools/package.sh keygen --key publisher.key --public-key publisher.pub` and the same with
   `index.key` and `index.pub`. Store them as the repository secrets `FP_PUBLISHER_KEY` and `FP_INDEX_KEY`
   (`gh secret set FP_PUBLISHER_KEY < publisher.key`), then move the private keys to offline storage.
2. In the repository settings, set Pages to deploy from GitHub Actions. To serve the source elsewhere, set the
   repository variable `FP_SOURCE_URL` to that HTTPS address and publish the workflow's Pages artifact there.

Each release: push a tag on a green `main` commit, such as `git tag -s v0.1.0 -m v0.1.0 && git push origin v0.1.0`.
The workflow publishes the image, signs the package and the source (the versions already published stay listed),
deploys the source to Pages and creates a GitHub release whose notes hold the values operators confirm. After
the first release, make the GHCR image package public and set the repository variable `FP_RELEASE_ENABLED` to
`true`: a weekly run then re-signs the index, which expires after 30 days. A version is never reused.

**Rotating keys.** A new publisher key needs a new key ID: set the repository variable `FP_PUBLISHER_KEY_ID`
(the default is `integrity.keyId` in `plugin.json`) and replace `FP_PUBLISHER_KEY`, and ask operators to trust
the new key before the first release it signs. Keep the old key trusted while installations still run versions
it signed. A new index key changes the source's fingerprint, so operators must add the source again; the
release fails until the published index is removed or re-signed by hand.

## Installing

An administrator with the platform's `platform.sources.manage` permission does this in the Administrative Shell,
with the values from the release notes:

1. **Sources**: add the source address (for example `https://OWNER.github.io/REPOSITORY/`) with its index key
   fingerprint. A copy of the source tree in a directory under the installation's `runtime/sources/` is added as
   `file:///sources/NAME/` instead, for offline installations.
2. **Publishers**: trust the publisher key (key ID, public key and fingerprint) for the namespace
   `{{ cookiecutter.publisher }}`.
3. **Available plugins**: install `{{ cookiecutter.plugin_name }}` and confirm the review. The platform
   fetches and verifies the package, provisions its database, and enrolls and activates the workload.

## License

{{ cookiecutter.license }}. See [LICENSE](LICENSE), [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)
and the license texts in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
