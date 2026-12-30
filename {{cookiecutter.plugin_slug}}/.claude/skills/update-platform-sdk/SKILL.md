---
name: update-platform-sdk
description: Move the plugin to a newer FuzzyPeanut platform commit or to published SDK packages, updating the Python SDK pin, vendored contracts, test fixtures copied from the platform, lockfiles and the license inventory together. Use when the platform changes a contract this plugin uses or when the SDKs become available on PyPI and npm.
---

# Update the platform SDK and contracts

Everything taken from the platform repository moves together, pinned to one commit.

## Pinned items

| Item | Where |
| --- | --- |
| Python SDK | `backend/pyproject.toml` (`[tool.uv.sources]`, `rev = "<commit>"`) and `backend/uv.lock` |
| Suite manifest | `compat/suite.json` (`platform.commit`, the same commit) |
| Manifest schema | `contracts/plugin-manifest.schema.json`, recorded in `contracts/README.md` |
| Interface contracts | `contracts/fp.*.openapi.json`, if the plugin provides or uses an interface (from `contracts/services/`). The Registry accepts only the published bytes. |
| DB provisioning copy | `tests/fixtures/provision-db.sh` (from `components/deploy/helm/fuzzypeanut/provision-db.sh`) |
| Mount contract mirror | `web/src/context.ts` (from `components/sdk-typescript/src/index.ts`, `MountContext`) |
| Contract links | `AGENTS.md` section 2 and the commit it names |

## Steps

1. Pick the new commit `NEW` of github.com/fuzzypeanut/fuzzypeanut (a release tag when one exists). Read the
   changes to the contracts above between the old and new commit; note anything that affects this plugin.
2. Update the `rev` in `backend/pyproject.toml` (and the `fuzzypeanut-sdk==` version if it moved), then
   refresh the lock: `bash tools/uv.sh lock --upgrade-package fuzzypeanut-sdk`.
3. Replace the vendored files with the upstream bytes at `NEW` (download the raw files; do not edit them),
   and update `contracts/README.md`, `tests/fixtures/provision-db.sh`'s header comment, and the commit in
   `AGENTS.md`.
4. Reconcile `web/src/context.ts` with upstream `MountContext` (an application; a provider has no `web/`).
5. Adapt code to any contract change. Update `plugin.json` `sdks` ranges if the SDK version moved.
6. Set `compat/suite.json` `platform.commit` to `NEW`.
7. `bash tools/licenses.sh`, then `bash tests/run.sh` and `bash tests/compat.sh`. If the weekly latest-platform
   run found the incompatibility that prompted this update, add its regression test under `tests/compat/`
   first (see `compat/README.md`).

## Switching to published packages

When `fuzzypeanut-sdk` is on PyPI: delete its `[tool.uv.sources]` entry, keep the exact
`fuzzypeanut-sdk==X.Y.Z` requirement, run `bash tools/uv.sh lock`, and drop `git` from the Dockerfile build stage
and `tools/uv.sh` if nothing else needs it. Do the same for `@fuzzypeanut/sdk` on npm if you adopt its types
instead of `context.ts`. Remove the "not yet published" note in `AGENTS.md` section 16.
