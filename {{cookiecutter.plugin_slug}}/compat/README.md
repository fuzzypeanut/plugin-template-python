# Platform compatibility

`suite.json` is the pinned suite manifest: the exact platform this plugin is qualified against, and the
exact releases of any other components it is qualified together with (`components`, each
`{"id": ..., "repository": ..., "version": ..., "commit": ...}`). Change it only in a pull request whose
CI passes, and move the SDK pin in `backend/pyproject.toml` (and `backend/uv.lock`) to the same platform commit in that change.

`bash tests/compat.sh` qualifies against the pinned platform; CI runs it on every pull request and push.
`bash tests/compat.sh latest` qualifies against the newest platform (its latest release tag, or `main`
until the platform publishes releases); the Compatibility workflow runs it every week, so a platform
change that breaks this plugin is reported before anyone relies on it.

## Every compatibility bug becomes a regression test

When the plugin and the platform, or the plugin and another component, turn out to be incompatible:

1. Add a test under `tests/compat/` that fails on the incompatible combination and passes on the fixed
   one, and name the issue it covers.
2. Add the counterpart test to every other repository involved (the platform, or the other component's
   `tests/compat/`), so each side keeps the pairing working on its own CI.
3. Fix the bug, and move `suite.json` to the combination that now passes.

Each `tests/compat/*.sh` runs from the repository root with `FP_PLATFORM_DIR` (a checkout of the
platform under test), `FP_PLATFORM_COMMIT` and `FP_COMPAT_MODE` (`pinned` or `latest`). Like every other
test here it must run its tools in pinned containers and exit non-zero on failure.
