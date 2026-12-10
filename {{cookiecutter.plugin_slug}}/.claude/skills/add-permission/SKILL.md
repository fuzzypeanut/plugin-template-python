---
name: add-permission
description: Add a new permission to the plugin (for example an admin or read-only audience) with its own route registration, backend check, fixture and tests. Use when a feature should be available to some members but not all.
---

# Add a permission

A route registration names exactly one permission, and the Gateway and Authorization check that permission
for the whole route prefix. A second permission therefore needs a second route registration with its own,
non-overlapping prefix.

## Steps

1. **Manifest** (`plugin.json`):
   - add `{"id": "<plugin id>.<name>", "description": "<what members can do, in plain words>"}` to
     `permissions.definitions`
   - add `{"id": "<plugin id>.<name>", "optional": false}` to `permissions.requests`. Use `optional: true`
     only if the plugin works without it; the feature must then hide itself when the grant is missing.
   - add a route: `{"id": "<route key>", "prefix": "/api/v1/plugins/<plugin id>/<segment>", "service": "api",
     "methods": [...], "contract": {"path": "/api.openapi.json", "digest": "sha256:000…"}, "permission": "<plugin id>.<name>"}`
2. **Prefixes must not overlap** for intersecting methods. The existing route `api` owns
   `/api/v1/plugins/<plugin id>` and everything under it, so a second route under the same prefix overlaps.
   Restructure first: give the existing route a segment of its own (for example
   `/api/v1/plugins/<plugin id>/app`) and the new one another (`.../admin`), updating `PREFIX`, the
   routes, `api.openapi.json`, the frontend paths and the tests together.
3. **Backend**: in `backend/src/fp_plugin_api/plugin.py` add constants for the new route ID, permission and prefix. Generalize
   `member` to take the `(route, permission)` pair, and call it with the pair that matches the handler's
   route. A handler must check the permission of the route it is mounted under, not a stronger or weaker one.
4. **Fixture**: extend `tests/fixtures/authorization.py` so it accepts the new `(action, resource id)` pair and
   still rejects mismatches. The fixture must keep proving the plugin asks the exact question.
5. **Tests**: a member allowed for one permission and denied for the other gets 403 on the other route.
6. Requesting a new permission requires operator re-approval on upgrade. Mention it in the release notes.
7. Run `bash tests/run.sh`.
