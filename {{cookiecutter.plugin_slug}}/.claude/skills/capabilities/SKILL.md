---
name: capabilities
description: Provide a versioned capability to other FuzzyPeanut plugins or consume one optionally, including the manifest declarations, contract copies, runtime binding checks and the rule that the plugin must work when counterparts are absent. Use for any cross-plugin integration.
---

# Provide or consume a capability

Plugins cooperate only through declared, versioned capabilities with OpenAPI contracts. Never call another
plugin's private API, read its database, or hardcode its address.

## Provide a capability

1. Choose an ID under your plugin: `<plugin id>.<capability>` and a SemVer version (start at `1.0.0`).
2. Write the contract `<capability>.openapi.json` at the repository root. Keep it minimal: return
   references and the fields consumers truly need, never whole records.
3. Serve it on a route of yours. Add to `plugin.json`:
   `capabilities.provided += {"id": "...", "version": "1.0.0", "route": "<route id>", "contract": {"path": "/<capability>.openapi.json", "digest": "sha256:000…"}}`
   (`tools/package.py` fills the digest and ships the file).
4. The provider re-checks the calling member's access on every call, exactly as for its own UI.
5. Compatible changes bump the minor version; breaking changes need a new major version alongside the old one.

## Consume a capability (always optional unless your plugin is useless without it)

1. Copy the provider's contract byte-for-byte to `contracts/<provider-capability>.openapi.json` and record its
   source and commit in `contracts/README.md`. Add a test that the copy is unchanged if you can fetch the
   source in CI.
2. Declare it: `capabilities.consumed += {"id": "<provider capability id>", "range": ">=1.0.0 <2.0.0", "contract": {"path": "/contracts/<file>", "digest": "sha256:000…"}, "optional": true}`.
3. Frontend: subscribe with `context.subscribeOptionalCapabilities?.(bindings => …)` and unsubscribe on
   unmount. A capability is available only while `bindings[id]` is present; hide or disable the dependent
   feature otherwise. Missing, unauthorized, unavailable and degraded all mean "not available".
4. Requests to the provider go through the platform routes named in its contract, from the member's own
   authorized session. Bytes move only through the member's requests; store references, not copies.
5. Test both states: the feature works when bound, and the rest of the plugin works when it is absent.

`tools/package.py` already binds `capabilities.*.contract` paths. It reads each file from the repository
root by its manifest path.
