---
name: release
description: Cut a signed release of the plugin by tagging a version, including first-time publisher key setup, version rules, release notes and post-release checks. Use when the user asks to release, publish, tag or ship a version.
---

# Release

Releases are built and signed by `.github/workflows/release.yml` on GitHub-hosted runners, never on a
laptop. Pushing a tag publishes to GHCR and creates a public GitHub release, so confirm with the user before
pushing the tag.

## First time only: publisher key

1. `bash tools/package.sh keygen --key publisher.key --public-key publisher.pub`. Both files are
   git-ignored; never commit either.
2. Store the contents of `publisher.key` as the repository secret `FP_PUBLISHER_KEY`
   (`gh secret set FP_PUBLISHER_KEY < publisher.key`), then delete `publisher.key` securely or move it to
   offline storage the user controls. Never paste it into chat, issues or logs.
3. Give operators the printed raw public key and the publisher namespace from `plugin.json`.

## Each release

1. Choose the version (SemVer 2.0.0): patch for fixes, minor for compatible features, major for breaking
   API or capability changes. Pre-releases: `0.2.0-rc.1`. A version can never be reused.
2. Run skill `admission-review`.
3. Check `plugin.json` `upgrade.from` covers the versions users may have installed.
4. Make sure `main` is green in CI, then tag the exact commit:
   `git tag -s vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z` (after the user confirms).
5. Watch the Release workflow (`gh run watch`). It builds AMD64 and ARM64 images natively, joins them into
   one OCI index, fills digests from the exact outputs, signs, verifies, and attaches `manifest.json`,
   `main.js`, `api.openapi.json`, `LICENSE` and `THIRD_PARTY_LICENSES.md` to the GitHub release.
6. First release only: make the GHCR package public (GitHub → Packages → the image → settings).
7. Edit the release notes: new permissions (operators must re-approve), migrations, upgrade strategy, known
   issues.

## If the release workflow fails

Fix the cause on `main`, then release a new version. Do not move or reuse a tag that has published
artifacts. Delete a tag only if nothing was published from it.
