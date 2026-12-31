---
name: capabilities
description: Provide a service to other FuzzyPeanut plugins or use one, with one selected provider or many, from the member's browser or between servers with an administrator's grant. Covers the manifest, platform interfaces such as fp.mail.receiver, contract copies, verification of calls, retries and the rule that the plugin must work when counterparts are absent. Use for any cross-plugin integration.
---

# Provide or use a service of another plugin

Plugins cooperate only through declared, versioned capabilities with OpenAPI contracts. Never call another
plugin's private API, read its database, or hardcode its address. The normative text for everything below is the
platform contract `contracts/services/v1.md` at the commit that `AGENTS.md` names. The platform's guide
`docs/calls-between-applications.md` at the same commit, still a draft, explains it with examples; the contract decides.

## Choose the form

| You need | Form | Authority |
| --- | --- | --- |
| One provider for the organization, called from the page | Capability with a normal binding | The member's session |
| Several providers side by side, called from the page | Interface with `"providers": "many"` | The member's session |
| Your server calls while a member's request is handled | Call for a member | That member's delegation, valid for seconds |
| Your server calls later, with no member | Call by grant | A grant that an administrator confirmed for one provider, one interface, one destination |

A declaration gives no right. Installing a plugin grants no call.

An **interface** is a contract that the platform publishes under a name below `fp.`, for example `fp.mail.receiver`.
Only the platform defines interfaces. For anything else, use a capability of your own.

## Provide a capability of your own

1. Choose an ID under your plugin: `<plugin id>.<capability>` and a SemVer version (start at `1.0.0`).
2. Write the contract `<capability>.openapi.json` at the repository root. Its paths begin below the offered route,
   such as `/greeting`: with a full address no page could call them. Keep it minimal: return
   references and the fields consumers truly need, never whole records.
3. Serve it on a route of yours. Add to `plugin.json`:
   `capabilities.provided += {"id": "...", "version": "1.0.0", "route": "<route id>", "contract": {"path": "/<capability>.openapi.json", "digest": "sha256:000…"}}`
   (`tools/package.py` fills the digest and ships the file).
   Use no parameter where another route of yours begins below the offered one, for example `/{id}` beside a route
   `/administer`: the Gateway chooses the route by the whole address and checks the permission of that route.
4. The provider re-checks the calling member's access on every call, exactly as for its own UI.
5. An operation that another plugin's **server** may call says so in the contract with `x-fp-service-call`: `member`,
   `call` or `return`. Without the mark it is for browsers only. If one request can fit two operations of different
   kinds, an unmarked one included, the platform allows none of the file: do not put `/items/{item}` beside
   `/items/export` with another mark.
   The contract of a capability with such marks is an OpenAPI file in JSON of at most 256 KiB with at most 64 marked
   operations.
6. A capability that is used by grant also needs the operations `/destinations` and `/destinations/{destinationId}` of
   the services contract, so that an administrator can choose where the grant leads.
7. Compatible changes bump the minor version; breaking changes need a new major version alongside the old one.

## Provide a platform interface

The template's answer `example=provides-service` generates a working provider of `fp.mail.receiver` with two
destinations (backend modules `mail_receiver` and `services`, and `tests/services.py`). Copy its shape.

1. Copy the interface's contract byte for byte to `contracts/` and record it in `contracts/README.md`.
2. Add a route of its own for it, and the capability with `"interface": "fp.…"`. The capability's `id` stays below your
   plugin ID, `version` is the version of the interface, and route and capability name the same contract file.
3. The operations `/destinations` and `/destinations/{id}` are requests of a member: authorize them with the ID
   and permission of that route (skill `add-permission`). Return only destinations that this member may open to another application. A destination ID is stable and
   never used again for something else.
4. Every other operation starts with `by_grant` (backend module `services`). Take the organization, the calling plugin and the
   destination from its answer. A destination, organization or sender in the body decides nothing.
5. Store the operation ID and the effect in one transaction, answer only after the commit, and give a repeat the same
   answer. Call `still_allowed` as the last step before the commit. If an effect must never follow a disabling, for
   example a payment or a deletion, ask the SDK for the state of the grant directly before the commit, even when the verification
   is fresh. A short gap up to the commit remains.
6. Refuse for good only what can never be accepted. An answer such as 422 ends the sender's attempts, so accept every
   value that the contract allows, ignore a hint that you cannot use, and never accept content that you then drop
   without saying so. The example refuses attachments and marks a record whose text is missing or cut; a real
   receiver of email fetches the parts with the return operation, from a job stored with the delivery.
7. When nothing was decided (`UNAVAILABLE`), answer 503. Never treat a missing answer as a yes or as a final no.
8. Let people close a destination in your plugin. That must work without any right at the platform. In the example,
   every member who may use the plugin can open and close destinations for the whole organization and sees sender and
   subject of everything that arrived. In your plugin, show a record only to people who may read that destination, and
   give opening and closing a permission of its own if not every member may decide (skill `add-permission`). The
   operations `/destinations` must then follow that permission.
9. As it stands, the package serves consumers that use `"providers": "many"`, as mail applications do. A consumer with
   `"one"` needs a provider that an administrator can select, and that needs an entry in `providerDeclarations` for the
   capability (platform contract `contracts/plugin-manifest.md`). `tools/package.py` does not fill the digests of
   such an entry; extend it when you add one.

## Use a service

The template's answer `example=uses-service` generates a working consumer (backend module `outbox`, `web/src/Outbox.svelte`).

1. Copy the contract byte-for-byte to `contracts/` and record its source and commit in `contracts/README.md`. Add a
   test that the copy is unchanged if you can fetch the source in CI.
2. Declare it: `capabilities.consumed += {"id": "<capability or interface>", "range": ">=1.0.0 <2.0.0", "contract": {"path": "/contracts/<file>", "digest": "sha256:000…"}, "optional": true}`,
   for an interface or a call between servers also `"providers": "one"` or `"many"`. `many` must be optional. If the
   interface has return operations that you offer, `returnRoute` names your route for them.
3. One provider, from the page: subscribe with `context.subscribeOptionalCapabilities?.(bindings => …)` and unsubscribe
   on unmount. A capability is available only while `bindings[id]` is present.
4. Many providers, from the page: `context.services?.providers(interface, major)` lists what this member may use, and
   `context.services.request(pluginId, interface, major, path)` calls one. Name a plugin, never an address.
5. By grant: let a member with the platform's permission `platform.connections.manage` choose provider and destination
   on your page and request the grant there (`POST /api/v1/services/grants`). It works only after it is confirmed in the
   Administrative Shell, and a request that nobody confirms ends after 7 days. A grant ID that
   comes from a page says nothing about its target: before you store it, and with every answer of `grant_states`, compare
   consumer, provider, interface, major version, destination and directions with what you use it for. Store the grant ID with each
   piece of work, so that a later choice never redirects work that waits. The choice decides which application receives
   the organization's new data. In the example every member who may use the plugin can make it; give it a permission of
   its own if not every member may (skill `add-permission`).
6. **Keep the work yourself.** Store it before the first attempt, send it from a worker, and keep the same operation ID
   for every attempt. The platform and the SDK repeat nothing. The page keeps that ID too until it knows the outcome.
   Wait as long as the provider asks (`Retry-After`, `retryAfterSeconds`). Remember when an attempt had an unknown
   outcome, and give up nothing without a person: hold it, and let them try again or discard it.

| Answer | What to do |
| --- | --- |
| `Retry`, `Unavailable` | The provider did not get it. Try again later, with growing pauses (`retry_pause`). |
| `Unknown` | It may have happened. Repeat only if the interface allows it, with the same operation ID. |
| `Refused` | A decision. Hold the work for a person. Only `NOT_CONFIRMED` can still change by itself. |
| `Answer` | The provider's own answer, also 404, 409 or 422. The interface says what it means. |

7. While you handle a call from another plugin, name it as the parent of your own calls, so the platform can end loops.
   Each SDK has its own way: `services.handling(call)` in Python and TypeScript, the field `parent` of the request in Rust.

## Always

- The plugin starts, stays healthy and is useful when no provider exists, answers or is allowed. Missing, unauthorized,
  unavailable and degraded all mean "not available".
- Bytes move only through the calls above; store references, not copies, unless the interface hands content over.
- Never log a body, a query, a label or a destination ID.
- `application.json` has the entry `services` as soon as `plugin.json` has a use with `providers`, offers a platform interface
  (field `interface`), or offers a contract with `x-fp-service-call`. The generated startup code accepts it. Without the entry every call ends with `Unavailable`.
- Test: works when connected; works when absent; a repeat has one effect; a lost answer; a withdrawn grant; another
  organization, plugin, destination and direction. `tests/fixtures/authorization.py` stands in for the platform and
  refuses wrong questions. It proves that you ask correctly, not that the platform answers so.

## Move an existing plugin

A plugin from an older template keeps working unchanged. To provide or use an interface, make one change of it all:

1. Move to a platform commit that has `contracts/services/v1.md` (skill `update-platform-sdk`): SDK, manifest schema,
   `web/src/context.ts`.
2. Take the backend module `services`, `tests/services.py`, `tests/fixtures/authorization.py` and `tests/fixtures/make-fixtures.sh` from
   a project freshly generated with the matching `example`, and the lines with `FIXTURE_SERVICES` of its `tests/run.sh`.
3. Let the startup code accept the entry `services` of `application.json`, or the plugin never starts. Authorize each route with its own ID and
   permission, and allow a larger body only where the interface needs it.
4. Add the manifest fields, the contract copy, a migration with the next free number, the handlers and their tests.
5. Run `bash tests/run.sh` and `bash tests/compat.sh`. Say in the release notes that the new version needs a platform
   with calls between applications: an older one refuses the package, because it does not know the fields.

`tools/package.py` already binds `capabilities.*.contract` paths. It reads each file from the repository
root by its manifest path.
