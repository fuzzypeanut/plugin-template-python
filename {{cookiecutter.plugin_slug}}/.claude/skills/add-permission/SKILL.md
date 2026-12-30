---
name: add-permission
description: Add a new permission to the plugin (for example an admin or read-only audience) with its own route registration, backend check, fixture and tests. Use when a feature should be available to some members but not all.
---

# Add a permission

A route registration names exactly one permission, and the Gateway and Authorization check that permission
for the whole route prefix. A second permission therefore needs a second route registration with a prefix of its own.

## Steps

1. **Manifest** (`plugin.json`):
   - add `{"id": "<plugin id>.<name>", "description": "<what members can do, in plain words>"}` to
     `permissions.definitions`
   - add `{"id": "<plugin id>.<name>", "optional": false}` to `permissions.requests`. Use `optional: true`
     only if the plugin works without it; the feature must then hide itself when the grant is missing.
   - add a route: `{"id": "<route key>", "prefix": "/api/v1/plugins/<plugin id>/<segment>", "service": "api",
     "methods": [...], "contract": {"path": "/api.openapi.json", "digest": "sha256:000…"}, "permission": "<plugin id>.<name>"}`
2. **The new prefix may lie below the existing one.** Within one plugin a request goes to the route with the longest
   matching prefix, so `/api/v1/plugins/<plugin id>/admin` is checked only with the new permission, and everything else
   below `/api/v1/plugins/<plugin id>` with the old one. Two routes with the same prefix and a common method are
   refused. Check that no path of the old route falls below the new prefix by accident.
3. **Backend**: in `backend/src/fp_plugin_api/plugin.py` add constants for the new route ID, permission and prefix.
   Call `member` with the route ID and the permission that match the handler's route. A handler must check the permission of the route it is mounted under, not a stronger or weaker one.
4. **Fixture**: add the new pair to `FIXTURE_ROUTES` where `tests/run.sh` starts `tests/fixtures/authorization.py`, for
   example `-e FIXTURE_ROUTES=api:use,admin:manage` (route ID and the last part of the permission). The fixture must keep proving the plugin asks the exact question.
5. **Tests**: a member allowed for one permission and denied for the other gets 403 on the other route.
6. Requesting a new permission requires operator re-approval on upgrade. Mention it in the release notes.
7. Run `bash tests/run.sh`.
