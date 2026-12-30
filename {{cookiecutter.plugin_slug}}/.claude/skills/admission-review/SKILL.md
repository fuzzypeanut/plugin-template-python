---
name: admission-review
description: Review the plugin package against the FuzzyPeanut Registry's admission checks and this repository's rules before a release or a significant change. Use before tagging a release, after manifest changes, or when asked to audit the plugin.
---

# Admission review

Work through every item and report each as pass, fail or not applicable, with evidence (file and line, or
command output). Do not mark an item passed without checking it.

## Automated

- `bash tests/run.sh` ends with `All tests passed.` (includes schema validation, namespace rules, signature
  and digest verification, and the tamper check).
- `bash tools/licenses.sh` passes and `git diff --exit-code THIRD_PARTY_LICENSES.md THIRD-PARTY-NOTICES.txt` is clean.

## Registry admission checks (contracts/plugin-manifest.md)

| Code | Check here |
| --- | --- |
| NAMESPACE_VIOLATION / DUPLICATE_ID | `id` is `<publisher>.<slug>`; every permission, capability, resource type, event and setting ID starts with `id.`; no duplicate route, service, permission, capability or setting IDs |
| ROUTE_CONFLICT | every prefix starts with `/api/v1/plugins/<id>`; no two routes have the same prefix and a common method (one may lie below another of this plugin, and the longest prefix decides); no percent-encoding |
| REFERENCE_UNKNOWN / CONTRACT_MISMATCH | each route's `service` exists; each route's `permission` is defined and requested; each provided capability names an existing route; every contract path is a file `tools/package.py` ships; `frontend.entrypoint` is among `frontend.assets` |
| INTERFACE_UNKNOWN / CONTRACT_MISMATCH / INVALID_MANIFEST | each `interface`, and each consumed ID below `fp.` with `providers`, is an interface of the pinned platform; its contract is the published file byte for byte and `version` is published; `many` has `"optional": true`; `returnRoute` has `providers`, names a route of this plugin, and the interface has return operations; no two capabilities offer the same interface and major version |
| ARTIFACT_MISMATCH | digests come only from `tools/package.py`; the image is referenced by digest; `verify` passes |
| SIGNATURE_INVALID / PUBLISHER_UNTRUSTED | `integrity.keyId` names your publisher key; operators were given the matching public key for the `publisher` namespace |
| GRANT_REQUIRED | every newly requested permission is called out in release notes (operators must re-approve) |
| WORKLOAD_POLICY / MIGRATION_POLICY | `resources` are realistic; `storage.database` matches reality; `migration.targetRevision` is the latest migration; `upgrade.from` covers the versions you tested; destructive changes use `maintenance` with a documented recovery |
| SDK_INCOMPATIBLE | `sdks.python` covers the SDK version in `uv.lock`. The Registry compares each `sdks` range with the SDK releases of its platform. A range keeps the plugin off an older platform only if that platform has an older SDK version and you raise the lower bound to the version you need; the generated ranges start at `0.1.0` |
| CONFIGURATION_CONTRACT_WITHDRAWN | no route uses the contract `/contracts/plugin-configuration/v1.openapi.yaml`; declare the settings in `settings` and serve settings v1 instead |
| (no code) | `platform` and `frontend.mountApi` ranges are ones you built against. Nothing compares `platform` with the platform's version, so do not rely on it (PLATFORM_INCOMPATIBLE is reserved). A frontend whose `mountApi` range excludes the Shell's mount API is admitted, but the Shell does not get it |

## Code rules (AGENTS.md section 3)

- Every handler begins with `member`, or with `by_grant` for a call of another plugin; no route bypasses it (read every
  `Route` in `backend/src/fp_plugin_api/main.py`).
- A call of another plugin takes organization, plugin and destination only from the verified call, asks `still_allowed`
  before a lasting effect, and gives a repeated operation ID one effect.
- The people who may open or close a destination, choose the application that receives data, or read what arrived are the
  ones that the plugin means: the examples allow all three to every member with `<plugin id>.use`.
- The plugin starts and stays healthy without any provider of what it consumes.
- Every SQL statement is scoped by organization (and subject for personal data).
- No secrets, tokens or member content in logs or error bodies.
- No outbound network calls beyond Authorization, PostgreSQL and the platform's private endpoint for calls between
  applications (only through the SDK) unless an egress profile is declared.
- The frontend uses only `context.request`, cleans up on unmount, and emits only `dist/main.js`.
- `plugin.json` `license` matches `LICENSE`; `bash tools/licenses.sh` passes.

## Report

List failures first with the fix you propose. State plainly what could not be checked (for example, live
Registry admission needs a released platform).
