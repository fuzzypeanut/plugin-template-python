---
name: add-api-route
description: Add or change an HTTP endpoint in the plugin backend, with authorization, tenant scoping, the OpenAPI contract, the manifest route and tests. Use for any new or modified API path or method.
---

# Add or change an API route

## Rules that apply

- Paths live under `PREFIX` (`/api/v1/plugins/<plugin id>`). The route registration in `plugin.json`
  covers that prefix and everything below it.
- Every handler calls `member(state.authority, request.headers)` **first**: before reading the body, before
  any query, before revealing whether a resource exists.
- Every query binds the member's `organization`; personal data also binds `subject`. Return 404 (not 403)
  for resources outside the member's scope so existence does not leak.
- Accept JSON only with `Content-Type: application/json`, parse with `strict_object()` (no unknown or
  duplicate fields), validate lengths and characters, and raise `Fault("INVALID_REQUEST")` (400) on any problem.
- Errors use the existing `Fault` codes. Add a new code only if clients must act on it differently, and add
  it to `api.openapi.json`.
- Mutations that a client may retry after a network failure (creating things) take an `Idempotency-Key`
  header (UUID) and store the outcome; updates of existing records use a revision (`If-Match`) check.
  `PUT` of a whole value, like the greeting, is naturally idempotent.
- Keep bodies small: read them with `fault.body()`, which stops at 16 KiB. Raise it only with a reason.

## Steps

1. Write the handler in the feature module (`backend/src/fp_plugin_api/<feature>.py`), following
   `greeting.py`, and decorate it with `@guarded`.
2. Register it in `routes` in `backend/src/fp_plugin_api/main.py`:
   `Route(f"{PREFIX}/things/{id}", thing.read, methods=["GET"])` (Starlette path parameters use `{id}`, read
   with `request.path_params["id"]`).
3. Add the methods you serve to `registrations.routes[].methods` in `plugin.json`. Do not list methods you do
   not serve. GET implies HEAD.
4. Document the path in `api.openapi.json`, without the plugin's prefix (`/things/{id}`): operationId, description, `security: [{"delegation": []}]`,
   request schema with `additionalProperties: false`, every response code you return.
5. If the route needs a different permission than the existing one, stop and use skill `add-permission`.
6. Tests:
   - unit tests for validation and pure logic in `backend/tests/test_<feature>.py`
   - `tests/service.py`: success, 401 without delegation, 403 denied, 503 unavailable authority, 400 invalid
     input, cross-organization and cross-member isolation, and persistence where relevant
7. Frontend: call it with `context.request('/things/' + id, {method, body, signal: context.signal})`.
8. Run `bash tests/run.sh` and report the result lines.

## Check before finishing

- `grep -n "await member(" backend/src/fp_plugin_api/*.py` shows a call at the top of every new handler.
- Every SQL statement you added has an `organization = $n` predicate (or inserts the member's organization).
- `api.openapi.json` and `plugin.json` methods match the router exactly.
