---
name: customize-template
description: Turn the generated greeting example into this plugin's real feature. Use right after generating the project from the template, or when the user asks to replace the example, rename the feature, or set up the repository for the first time.
---

# Customize the template

The greeting feature is a working reference, not a placeholder. Replace it piece by piece, keeping the suite
green at every step.

## 1. Decide the feature

Write down, in the pull request description:
- the resources the plugin stores, and whether each is personal (organization + member) or shared within
  the organization
- the endpoints (method, path, request, response, errors)
- the permissions: usually one `<plugin id>.use`, plus one per distinct audience (see `add-permission`)
- what the UI shows and does
- measurable acceptance criteria, each mapped to a test

## 2. Replace the example, in this order

1. **Schema.** Add a new migration for your tables (skill `add-migration`). Leave `0001_greeting.sql` alone
   until nothing uses it; drop the table later in its own migration if you must, never by editing 0001.
2. **Backend.** Create `backend/src/fp_plugin_api/<feature>.py` modeled on `greeting.py`: every handler starts
   with `member`, every query binds the member's `organization` (and `subject` for personal data). Register
   routes in `main.py` (skill `add-api-route`). Delete `greeting.py` and its unit test once nothing
   references it.
3. **Health.** Point the `health` query in `main.py` at one of your tables.
4. **Contract.** Rewrite `api.openapi.json` to describe exactly the endpoints you serve.
   A provider also rewrites `greetings.openapi.json`, the contract of its capability: only what other plugins may use.
5. **Manifest.** Update `plugin.json`: description, permission descriptions, route `methods`,
   `migration.targetRevision`, and `resources` if your workload needs more than 250 mCPU / 64 MiB.
   Declare each setting you add in `settings`, or keep `[]`. `backend/examples/settings.py` shows how the
   levels combine; to delete it, also remove its steps from `tests/compat.sh`, its `ruff` entry in
   `backend/pyproject.toml`, its README section, and its row in section 10 and its name in section 8 of
   `AGENTS.md`.
6. **Frontend.** Replace `web/src/Greeting.svelte` and update `main.ts` (skill `frontend-view`).
7. **Tests.** Rewrite the `greeting` and `persisted` steps in `tests/service.py` for your feature, keeping
   the transport, readiness and authorization steps. Update `tests/run.sh` if you rename steps.
8. Run `bash tests/run.sh` and `bash tools/licenses.sh`.

## 3. Repository setup (once)

- Push to GitHub, then apply the branch protection in `CONTRIBUTING.md`.
- Optionally add a `BLOCKED_COMMIT_EMAILS` secret (private addresses that must never appear in history).
- When ready to release, follow skill `release` to create the publisher key.

## Done when

- No `greeting` identifiers remain unless intentionally kept.
- `plugin.json`, `backend/src/fp_plugin_api/plugin.py`, `api.openapi.json` and the routes agree on every route and permission.
- `bash tests/run.sh` ends with `All tests passed.` and you reported its output.
