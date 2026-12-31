# {{ cookiecutter.plugin_name }}: agent and contributor instructions

This file is the rulebook for anyone changing this repository, human or coding agent. Read it fully before
your first change, and again when a task touches an area you have not worked in. `CLAUDE.md` imports it.
Task procedures live in skills (`.claude/skills/*/SKILL.md`, listed at the end). Agents that do not load
skills automatically should open the matching `SKILL.md` and follow it.

## 1. What this repository is

`{{ cookiecutter.plugin_id }}` is a **FuzzyPeanut plugin**: a signed application package that a FuzzyPeanut
installation admits, provisions and runs. FuzzyPeanut is a self-hosted groupware platform. Its Gateway,
Shell, Identity, Authorization, Registry and deployment controller live in
[github.com/fuzzypeanut/fuzzypeanut](https://github.com/fuzzypeanut/fuzzypeanut). This repository contains
only this plugin and never edits platform code.

The plugin has these parts:

| Part | Where | What it is |
| --- | --- | --- |
| Backend workload | `backend/` | Python HTTPS service (Starlette, uvicorn, asyncpg) on a standalone CPython in a distroless glibc image. Owns its own PostgreSQL database. |
{% if cookiecutter.kind != "provider" -%}
| Frontend module | `web/` | One Svelte 5 + TypeScript ES module, `main.js`, that the Shell mounts into the workspace |
{% endif -%}
| Manifest | `plugin.json` | Declares identity, permissions, routes, services, frontend and upgrade policy. Digests and signature are filled at release. |
| API contract | `api.openapi.json` | OpenAPI 3.1 for every route the plugin serves. Its digest is bound into the manifest. |

It starts as a working example: each member keeps one greeting per organization. Replace the example with
your feature, but keep its shape (authorize, scope, validate, test).
{%- if cookiecutter.kind == "provider" %}

This repository was generated with the **provider** option: it is a `shared-capability-service` that
provides the versioned capability `{{ cookiecutter.plugin_id }}.greetings` (declared under
`capabilities.provided` in `plugin.json`, served on route `api` and described by `greetings.openapi.json`) to
other plugins, and it has no frontend module, so `web/` does not exist. Rename the capability with your
feature, and treat its contract as public: change it only compatibly, or publish a new major version.
{%- endif %}
{%- if cookiecutter.example == "provides-service" %}

It also contains the example of a **provided service**: it implements the platform interface `fp.mail.receiver` on the
route `mail-receiver`, with two destinations, and makes a record of each email that a mail application delivers
(`backend/src/fp_plugin_api/mail_receiver.py`). It keeps only the plain text that comes with a delivery, refuses attachments
and marks what is incomplete. A real receiver must fetch the missing parts from a durable job, because the mail
application may remove its copy 7 days after the acceptance. Section 6 has the rules for calls of other plugins.
{%- elif cookiecutter.example == "uses-service" %}

It also contains the example of a **used service**: an administrator chooses an application that provides
`fp.mail.receiver`, and a worker sends it test messages by grant (`backend/src/fp_plugin_api/outbox.py`). Section 6 has
the rules for calls to other plugins.
{%- endif %}

**Platform compatibility.** `compat/suite.json` pins the platform this plugin is qualified against; keep
the SDK pin in `backend/pyproject.toml` and `backend/uv.lock` on the same commit. `bash tests/compat.sh`
checks the pinned platform and runs on every pull request; a weekly CI run checks the latest platform.
Every compatibility bug becomes a regression test under `tests/compat/`, here and in each other repository
involved (`compat/README.md`).

## 2. Sources of truth

When documents disagree, this order wins:

1. The platform contracts at the commit this plugin pins (`1822f7bc9ec8e595ec6e777a2f21117f8263ef31`):
   - [Plugin manifest 1.0.0](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/plugin-manifest.md) and its schema (vendored at `contracts/plugin-manifest.schema.json`)
   - [Authorization for workloads](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/authorization/v1.openapi.json)
   - [Shell mount API](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/shell/v1.openapi.yaml), mirrored in `web/src/context.ts`
   - [Identity: workload readiness proofs](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/identity/v1.md)
   - [Application navigation](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/application-navigation-v1.md), [AI tools](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/ai/v1.md): only when you adopt them
   - [Calls between applications](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/services/v1.md): when you provide a service to other plugins or use one
   - [Settings v1](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/contracts/settings/README.md): server, organization and personal settings, when you add any
   - [Public CSS 0.3](https://github.com/fuzzypeanut/fuzzypeanut/blob/1822f7bc9ec8e595ec6e777a2f21117f8263ef31/components/design-system/README.md#public-css-03)
2. This file.
3. The code and tests in this repository.
4. Everything else: blog posts, other plugins, your memory of other frameworks.

Never guess a platform behavior. If a contract does not cover something, stop and say so instead of
inventing an API, header, claim or file path.

## 3. Non-negotiable rules

Breaking one of these is a defect even if every test passes.

**Security**
- Every application request is authorized through `member()` in `backend/src/fp_plugin_api/auth.py` **before** reading the body,
  touching the database or revealing whether something exists. No route skips it, and there is no debug
  bypass, feature flag or "local mode".
{%- if cookiecutter.example == "provides-service" %}
- The one other way in is a call of another plugin, verified with `by_grant()` in
  `backend/src/fp_plugin_api/services.py`. Its token covers the digest of the body, so the body is read first, within a
  limit, and used only after the verification.
{%- endif %}
- Fail closed. If Authorization is unreachable or answers anything but `allow`, return 403 or 503. Never
  fall back to the unverified token claims.
- Trust the delegation claims (`sub`, `organization_id`) only after Authorization has allowed that exact
  proof. Never accept an organization, user or role from the request body, query or custom headers.
- Reject requests that carry cookies. Browsers never talk to the workload directly.
- Never log tokens, proofs, credentials, database URLs or member content. Log identifiers and error codes.
- Error responses carry a stable `code` only, never stack traces, SQL or internal hostnames.
- Do not write your own cryptography, token parsing beyond what exists, TLS or authentication. Use the
  platform SDK, the standard `ssl` module, `cryptography` and other mature libraries.
- The workload gets no secrets, network access or permissions it did not declare in `plugin.json` and an
  operator did not approve. Do not add outbound network calls without declaring an egress profile.

**Data**
- This plugin owns exactly one PostgreSQL database. Never connect to another application's database,
  platform tables or a shared schema, and never copy another application's records. Cross-application
  features exchange references through declared capabilities.
- Scope every query by `organization` and, for personal data, by `subject`. A query without an
  organization predicate is a cross-tenant leak.
- Migrations are forward-only and additive (`expand`). Never edit an applied migration. Destructive
  changes need the maintenance procedure (skill `add-migration`).
- Uninstalling keeps data by default. Do not delete data on startup, on version change or in migrations.

**Boundaries**
- Do not modify vendored contracts (`contracts/`) or the copied platform script
  (`tests/fixtures/provision-db.sh`). Update them only through skill `update-platform-sdk`.
- No React. The first-party frontend stack is Svelte 5 + TypeScript + Vite.
- All builds and tests run in pinned containers. Do not install toolchains on the host or add steps that
  need them. The host needs Docker, bash and git, nothing else.
- Never mount the Docker socket into anything, and never touch containers, networks or volumes you did not
  create. Tests name everything after their own run and remove only that.

**Honesty**
- Never report a check as passed unless you ran it and saw it pass. Quote the command and its result.
- No fake API responses, placeholder buttons presented as features, skipped tests counted as passes, or
  silent scope reductions. Test fixtures and mocks are fine when they are clearly labelled as such and stay
  in `tests/`.
- If something is blocked (for example by a platform feature that does not exist yet), say what is blocked
  and why, then continue with work that does not depend on it.

## 4. How a request reaches this plugin

```
Browser ──HTTPS──▶ Gateway ──mTLS + delegation proof──▶ this workload ──▶ its PostgreSQL
   │                 │                                      │
   │  Shell mounts   │ authenticates the session,           └──▶ Authorization: "may this proof
   │  web/main.js    │ checks the route permission,              do <permission> on route <api>?"
   │                 │ forwards only to the approved,
   │                 │ fenced workload
```

1. The Shell loads `main.js` (bound by digest in the signed manifest) and calls `mount(target, context)`.
2. The module calls `context.request('/greeting')`. The Shell sends it to
   `/api/v1/plugins/{{ cookiecutter.plugin_id }}/greeting` with the member's session.
3. The Gateway authenticates the session and authorizes the route permission. Then it forwards the request
   over mutual TLS, with `Authorization: Bearer <delegation proof>` scoped to this route.
4. The workload asks Authorization about that same proof (`member()` in `auth`). Authorization verifies the
   signature, expiry, organization and current policy, and answers allow or deny.
5. The workload runs the query scoped to the member, then returns JSON.

## 5. Workload runtime contract

The deployment controller runs the backend image with a read-only root filesystem, no capabilities and
uid 999. It mounts the credential bundle read-only at `/run/fp/workload`:

| File | Use |
| --- | --- |
| `tls.crt`, `tls.key` | Server certificate for the HTTPS listener |
| `gateway-ca.crt` | CA for client certificates (Gateway, controller), PostgreSQL and Authorization TLS |
| `readiness.pk8` | Ed25519 key (PKCS#8 DER) for readiness proofs |
| `application.json` | `{"databaseUrl", "authorizationOrigin", "workloadIdentity"}` for this exact workload. When the plugin takes part in calls between applications, also `"services": {"origin"}`. A service with `"audit": true` also gets `"organization"` and `"audit": {"origin", "issuer", "key"}`, the key that writes to the organization's audit log |

The workload must:
- serve HTTPS on port 8080 and require a client certificate issued by `gateway-ca.crt`
- answer `GET /health` with 204 while it can serve (it checks the database)
- answer `POST /.well-known/fp/readiness` `{"challenge": "<uuid>"}` with `{"proof": "<EdDSA JWT>"}`, where
  `iss` = `sub` = `workload_identity`, `aud` = `fp.identity`, `jti` = the challenge,
  `scope` = `identity:workload-readiness`, and `exp` ≤ `iat` + 5. The controller verifies it at Identity
  before activating the plugin.
- run migrations only when started as `fp-plugin-api migrate`, with `FP_DATABASE_URL_FILE` naming a file
  that holds the migration role's URL. The server itself always uses the runtime role from
  `application.json`.
- write nothing to its filesystem. Use the database, or the platform storage API if you need objects.

The deployment controller writes `application.json` when it enrolls the workload, with these members only;
`tests/install.sh` proves the backend starts with the real file. Change the parsing only to match the controller.

## 6. Authorization model

- `plugin.json` defines permissions (`permissions.definitions`) and requests them (`permissions.requests`).
  A definition only creates a catalog entry. An operator approves a ceiling, and organizations grant it.
- Each route registration names exactly one permission. The workload checks that permission against the
  resource `{owner: <plugin id>, type: "platform.route", id: <route id>, capabilityVersion: "1.0.0"}` in
  the caller's organization. `backend/src/fp_plugin_api/plugin.py` holds these values. They must match `plugin.json`.
- Different permissions need different route registrations with prefixes of their own (for example
  `/api/v1/plugins/<id>/admin` for an admin permission). One may lie below another; the longest matching prefix decides. See skill `add-permission`.
- Calls between plugins run only through the platform and the SDK, never to an address of another plugin. A declaration in
  `plugin.json` gives no right. Without a member, an administrator's grant is needed for one provider, interface,
  destination and direction. Organization, calling plugin and destination come only from the verified call. The caller
  keeps its work and repeats it with the same operation ID. The plugin works without any provider. See skill `capabilities`.
- Per-resource access (sharing a document, group membership) is the plugin's own logic on top. Use the
  Authorization group-membership check for group rules, never a cached group list.

## 7. Data and migrations

- `backend/migrations/NNNN_description.sql`, applied by `fp-plugin-api migrate` (`backend/src/fp_plugin_api/migrate.py`):
  pending files in name order, all in one transaction, each recorded with its checksum in `plugin_migrations`.
  Changing an applied file makes migrate fail. The Dockerfile copies the directory into the image.
- Migrations run as the migration role, which owns the database. The runtime role gets SELECT, INSERT,
  UPDATE and DELETE on tables the migration role creates, through default privileges set at provisioning.
  Never `GRANT` or name roles in a migration: role names are installation-specific.
- `plugin.json` `services[].migration.targetRevision` must name the latest migration's number.
- Every table has `organization` in its primary key or a unique constraint, and every query filters on it.
- Keep large binary content out of PostgreSQL. Use the platform storage API, declared in the manifest.

## 8. Manifest rules (`plugin.json`)

The Registry refuses a package that breaks any of these. `tests/run.sh` checks the structural ones.

- `id` = `publisher` + `.` + slug. Every owned identifier (permissions, capabilities, resource types,
  events, extension points) starts with `id` + `.`. IDs match `^[a-z0-9]+([.-][a-z0-9]+)+$`, at most 128
  characters. Route, service and contribution keys match `^[a-z][a-z0-9]*(-[a-z0-9]+)*$`.
- Route prefixes start with `/api/v1/plugins/<id>`. No percent-encoding, and no two routes with
  the same prefix and a common method. List only the methods you serve (GET also implies HEAD).
- Every contract, frontend asset and image is bound by `sha256` digest. Images are referenced by
  repository plus digest, never by tag. `tools/package.py` fills the digests from exact build outputs.
  Never type a digest by hand.
- Versions are full SemVer 2.0.0. Ranges are space-separated comparators (`>=1.0.0 <2.0.0`), with no
  wildcards, `||` or carets. A published version can never be replaced: bump the version.
- `upgrade.from` is the range of installed versions this version can upgrade from. Use
  `strategy: "maintenance"` only with an explicit backup and tested restore procedure.
- `settings` declares every setting: an ID beneath `id` + `.`, title, description, type, levels (`server`,
  `organization`, `personal`) and, with more than one level, the combining rule (`backend/examples/settings.py`).
  Keep `[]` while the plugin has none. A declaration holds no values and grants no access.
- Requesting a new permission or changing an artifact digest requires operator re-approval. That is
  expected, not a bug to work around.
- `license` is an SPDX expression and must match `LICENSE`.
- The manifest is strict JSON, at most 256 KiB, with integer numbers only and no duplicate keys.

## 9. Frontend rules (`web/`)

- `src/main.ts` exports `mount(target, context)` and returns `{unmount}`. Render only inside `target`.
  Undo everything on unmount: listeners, timers, adopted stylesheets, subscriptions.
- Call your API only through `context.request(path)`, with paths relative to the plugin route. Pass
  `context.signal` so work stops when the Shell unmounts the module. Never call `fetch` on other origins,
  read cookies or store tokens.
- The build produces exactly one file, `dist/main.js`, with CSS inlined (see `vite.config.mjs`). The Shell
  loads only that digest-bound asset. Do not load scripts, fonts or styles from anywhere else.
- Style with Public CSS 0.3 classes (`fp-page`, `fp-page-header`, `fp-form`, `fp-field`, `fp-input`,
  `fp-button`, `fp-status`, `fp-table`, …) and semantic tokens (`--fp-color-*`, `--fp-space-*`). The
  Shell provides them and they follow light, dark and system appearance and density. Scope custom CSS
  under your component root, and prefix custom properties with your slug. Never style `html`, `body`, the
  Shell or other applications.
- Accessibility is required: labelled controls, keyboard operation, visible focus, `role="status"` or
  `role="alert"` for messages, no color-only meaning, and reflow at narrow widths.
- Optional capabilities: use `context.subscribeOptionalCapabilities`. Treat a capability as unavailable
  until a binding is reported. The feature must work without it. For an interface with many providers, use
  `context.services`, which is absent on a platform or in a place that does not offer it.
{%- if cookiecutter.example == "uses-service" %}
- One request goes to the platform itself: `POST /api/v1/services/grants`, same origin, to request a grant
  (`Outbox.svelte`). It only asks. Confirming happens in the Administrative Shell, never on this plugin's page.
{%- endif %}

## 10. Repository map and commands

| Path | Purpose |
| --- | --- |
| `backend/src/fp_plugin_api/main.py` | Startup, config, mTLS listener, health, readiness, migrate command, routes |
| `backend/src/fp_plugin_api/auth.py` | Delegation extraction and the Authorization check (`member`) |
| `backend/src/fp_plugin_api/greeting.py` | Example feature: handlers and validation |
{%- if cookiecutter.example == "provides-service" %}
| `backend/src/fp_plugin_api/mail_receiver.py`, `services.py` | Example of a provided service, and the verification of calls |
{%- elif cookiecutter.example == "uses-service" %}
| `backend/src/fp_plugin_api/outbox.py`, `services.py` | Example of a used service with its worker, and the verification of calls |
{%- endif %}
| `backend/src/fp_plugin_api/plugin.py` | Plugin ID, route ID, permission and prefix constants (must match `plugin.json`) |
| `backend/src/fp_plugin_api/fault.py` | Stable error codes and the handler wrapper that maps failures to them |
| `backend/src/fp_plugin_api/readiness.py`, `migrate.py` | Readiness proof; migration runner |
| `backend/examples/settings.py` | Runnable settings-levels example with the platform SDK (`tests/compat.sh` runs it). Not in the image. |
| `backend/tests/` | Backend unit tests |
| `backend/migrations/` | SQL migrations |
| `web/src/` | Frontend module (`main.ts`), mount contract types (`context.ts`), components |
| `plugin.json`, `api.openapi.json` | Manifest source and API contract |
{%- if cookiecutter.kind == "provider" %}
| `greetings.openapi.json` | Contract of the provided capability: only what other plugins may use |
{%- endif %}
| `contracts/` | Vendored platform contracts. Do not edit. |
| `tests/run.sh` | The full test suite |
| `compat/`, `tests/compat.sh`, `tests/compat/` | Platform compatibility: suite manifest, harness, regression tests |
| `tests/service.py` | Service test cases against the running image |
{%- if cookiecutter.example != "none" %}
| `tests/services.py` | The same for calls between plugins, with a stand-in for the platform |
{%- endif %}
{%- if cookiecutter.example == "provides-service" %}
| `tests/receiver_conformance.py` | Runs the platform's conformance checks (`contracts/conformance/`) against this receiver |
{%- endif %}
| `tests/fixtures/` | Test-only fixtures: certificates, Authorization stand-in, DB provisioning copy |
| `tests/install.sh`, `tests/install-browser.mjs` | CI only: install the dry-run release on the pinned platform through the Shells |
| `tests/withhold.sh`, `tests/withhold-test.sh` | Keeps the administrator's one-time invitation out of the installer's printed output, and its test |
| `tools/package.py` | Package, sign, verify and generate keys |
| `tools/release.sh`, `tools/release.py` | Release steps (image, referrers, package, signed source tree) and their dry run |
| `tools/licenses.sh`, `tools/notices.py`, `licenses/reviewed/` | License policy, inventory and texts; reviewed texts for what ships none |
| `.github/workflows/` | CI (tests on AMD64 and ARM64, licenses), DCO, history, compatibility, signed release with its dry run and install |

Exact commands (run from the repository root):

```bash
bash tests/run.sh                 # everything: unit, images, service, package, schema (about 5-10 minutes cold)
bash tests/compat.sh              # compatibility with the platform pinned in compat/suite.json (latest: add "latest")
docker build --target test .      # backend lint (ruff) and unit tests (pytest)
docker build -f web.Dockerfile .  # frontend type-check and build only
bash tools/licenses.sh            # regenerate the license inventory and texts, and enforce the policy
bash tools/uv.sh <args>           # uv in the pinned container, in backend/ (add, lock, run pytest)
```

Backend conventions:
- Queries go through asyncpg with `$1`, `$2` parameters. Never format values into SQL.
- Handlers are wrapped in `@guarded`, which turns a `Fault` into its response and anything else into 503.
  Raise `Fault("CODE")`; do not build error responses by hand.
- Keep the event loop free: blocking calls (the SDK, file reads) run in `asyncio.to_thread` or before the
  server starts.
- Read request bodies with `fault.body()` (16 KiB limit) and parse them with `strict_object()`, which
  rejects unknown and duplicate fields.
- Add dependencies with `bash tools/uv.sh add <name>==<version>`, pinned exactly. `ruff` (configured in
  `pyproject.toml`) must pass.

If Docker reports "all predefined address pools have been fully subnetted", rerun with
`FP_TEST_SUBNET=198.18.250.0/28` (any free private range). Never delete other networks to make room.

## 11. Testing discipline

- Every behavior change comes with a test that fails without it. Backend logic gets unit tests in
  `backend/tests/`, and HTTP behavior gets a case in `tests/service.py`.
- The service test runs the real image against real PostgreSQL over TLS with the platform's role model.
  Keep it that way. Do not replace PostgreSQL with SQLite or mocks.
- `tests/fixtures/authorization.py` is a labelled stand-in for the platform Authorization service. It
  asserts that the plugin asks the right question. When you add a route or permission, extend it so the
  test still proves the exact permission and resource are checked.
- Always cover: missing or denied delegation, unavailable authority (503), cross-organization and
  cross-member isolation, invalid input, and persistence across a restart.
- Before saying work is done, run `bash tests/run.sh` and report the result lines. CI runs the same suite
  on AMD64 and ARM64.
- Installation on the platform: the Release workflow's `install` job (`tests/install.sh`) installs the dry-run
  release on the platform pinned in `compat/suite.json`, built from source with its own installer, through the
  signed-source path in the Shells, and checks that the plugin serves. It needs a disposable CI host; never run it
  on a workstation, and do not claim it passed unless that job did.

## 12. Packaging, signing and releasing

- Releases are cut by pushing a `vX.Y.Z` tag (skill `release`; README, "Releasing"). Every step is in
  `tools/release.sh`, which `.github/workflows/release.yml` runs for real on a tag and as a dry run (test-only
  keys, a throwaway registry, then `tests/install.sh`) on every pull request. Change the steps there, never
  only in the workflow, so the dry run keeps proving the real path.
- A release: both architectures built natively into one OCI index with SBOM and provenance, scanned by Trivy
  (HIGH and CRITICAL fail), pushed to GHCR by digest with the notice bundle and Trivy report as referrers; the
  manifest with every digest filled, signed with `FP_PUBLISHER_KEY`; the source tree (`index.json`, platform
  contract sources v1, signed with `FP_INDEX_KEY`) listing this version after the published ones, served by
  GitHub Pages.
- Trivy exceptions: `tools/trivy-exceptions.txt` (Trivy ignorefile format) lists the owner-approved HIGH or
  CRITICAL findings that have no fix, one CVE per line with an `exp:` date and a comment giving the package,
  image, upstream status and reason. `tools/release.sh` refuses an entry without an expiry or past it, and the
  scan log shows every suppressed finding. Never add an entry without owner approval.
- Signing: Ed25519 over the RFC 8785 canonical JSON of the document without `integrity.signature`,
  base64url without padding, for the manifest (`tools/package.py`) and the source index (`tools/release.py`).
  Both refuse non-integer numbers and non-ASCII keys, so the canonical form is exact.
- Private keys never enter the repository, logs, artifacts or chat. Operators trust the publisher public key
  for the namespace `{{ cookiecutter.publisher }}` and add the source by its index key fingerprint.
- GHCR packages start private. Make the image package public before operators install from it.

## 13. Licensing

- This plugin is licensed `{{ cookiecutter.license }}` (`LICENSE` and `plugin.json`). Change both together.
- Dependencies must be permissively licensed (MPL-2.0 is accepted with its notice obligations). Strong
  copyleft, source-available and undeclared licenses must not ship. `tools/licenses.sh` enforces this, and
  CI fails when `THIRD_PARTY_LICENSES.md` or `THIRD-PARTY-NOTICES.txt` is stale. Exceptions need a recorded reason in
  `tools/license-exceptions.txt`.
- The image also ships a language runtime and distroless Debian packages. `tools/runtime-licenses.txt`
  records them with the libraries bundled in CPython, and `tools/licenses.sh` fails if the pinned base image
  or interpreter no longer matches it. The Dockerfile deletes `_dbm` (Berkeley DB) and `_tkinter` (Tcl/Tk)
  from the interpreter; do not bring them back.
- Whoever distributes the image must deliver the license texts. `tools/licenses.sh` writes them to `THIRD-PARTY-NOTICES.txt`:
  Python packages, the crates and the OpenSSL inside `cryptography`, CPython with its libraries, and the Debian packages.
  The image and the release carry the file; the frontend build puts the texts of its packages into `main.js`
  (`web/notices.mjs`). Both fail when a text is missing. Then read the project's license, put its text into
  `licenses/reviewed/NAME-VERSION.txt` (for the frontend `web/licenses/`), and never use a text that you did not find there. Only for a project
  that declares its license and publishes no text, use the standard text and say so in the first line.
- The FuzzyPeanut name and logo are trademarks of the FuzzyPeanut project. Do not use them as this
  plugin's name or branding.

## 14. Git workflow

- Work on a branch, never directly on `main`. One feature or fix per pull request.
- Sign off every commit (`git commit -s`). The DCO check fails otherwise.
- No force-pushes to shared branches, no history rewrites of `main`, no merging unrelated histories.
- Never commit secrets, keys, `.env` files, database dumps or generated credentials. `.gitignore` covers
  the common ones. Check `git status` before committing.
- Pin everything: container images by digest, Actions by commit SHA, Python and npm packages exactly
  (`==x.y.z`, `uv.lock` and `package-lock.json` committed, `uv sync --locked` / `npm ci`).

## 15. Keep it simple

Prefer the simplest implementation that meets the requirement. Every new dependency, container, service or
abstraction must justify itself. A library beats custom code, a standard beats a proprietary protocol,
PostgreSQL beats a new datastore, and configuration beats code. Do not build for hypothetical scale or
features nobody asked for. Simplicity never overrides security, correctness or data integrity.

## 16. Platform status you must know

- **SDKs are not on PyPI or npm yet.** The Python SDK is pinned to a commit of the platform repository
  (`[tool.uv.sources]` in `backend/pyproject.toml`). The frontend mirrors the mount contract in `web/src/context.ts`. Switch to
  published packages when they exist (skill `update-platform-sdk`).
- **Third-party plugins install from sources** (PRD 0031). An operator adds this plugin's signed source by
  its URL and index key fingerprint, then installs the plugin in the Administrative Shell (README,
  "Installing"). The Release workflow's `install` job proves that path on the pinned platform.
- **No public platform release exists yet** to qualify against. The service test is the strongest check
  available.

## 17. Skills

| Skill | Use it when |
| --- | --- |
| `customize-template` | First time: turn the greeting example into your plugin |
| `add-api-route` | Adding or changing an HTTP endpoint |
| `add-permission` | A feature needs a permission other than `.use` |
| `add-migration` | Changing the database schema |
| `frontend-view` | Building or changing UI in the module |
| `capabilities` | Providing a service to, or using one of, other plugins, also between servers |
| `admission-review` | Before a release: check the package against the Registry's admission rules |
| `release` | Cutting a signed release |
| `update-platform-sdk` | Moving to a newer platform commit or published SDKs |

## 18. When unsure

Stop and ask, or state the open question in your summary, rather than guessing. That applies especially
to anything touching authorization, tenant scoping, migrations or the manifest.
