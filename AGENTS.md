# Template maintainer instructions

This repository is a cookiecutter template. `{{cookiecutter.plugin_slug}}/` is the generated project; its
`AGENTS.md` is the rulebook for plugin developers and is the most important file here. Keep it accurate.

## Rules for changing the template

- **Both generated variants must pass their own suites** (`kind=application` and `kind=provider`). After any change, run:
  `bash tools/check-template.sh "$OUT" && bash "$OUT/hello-world/tests/run.sh" && bash "$OUT/provider/greeting-provider/tests/run.sh"`. CI runs the same on
  AMD64 and ARM64. Never claim a check passed that you did not run.
- **Each `example` must pass its own suite too**: `$OUT/services/mail-records` and `$OUT/services/test-sender`. With
  `example=none` the manifest stays what it was without the question: add a part of an example only behind its answer, in
  `hooks/post_gen_project.py` (whole files) or with `cookiecutter.example` (parts of a file).
- **Jinja awareness.** Cookiecutter renders every file not listed in `_copy_without_render`
  (`cookiecutter.json`). `{{`, `{%` and `{#` start Jinja syntax, so watch for shell `${#var}`, GitHub
  `${{ }}`, Svelte `{#if}` and Python `{{` in f-strings. Put such files in `_copy_without_render`, or
  avoid the sequences. In JSON, render user-supplied strings with `| tojson`.
- **Lockfiles are copied verbatim.** `backend/uv.lock` and `web/package-lock.json` must not depend on
  answers. That is why the backend package is always `fp-plugin-api` and the npm package is always `fp-plugin-web`.
  To change dependencies, edit the manifests in a generated project, regenerate the lockfiles there in the
  pinned containers (`bash tools/uv.sh lock`, `npm install` in the pinned Node image), and copy them back. Then copy back that project's regenerated
  `THIRD_PARTY_LICENSES.md` and `THIRD-PARTY-NOTICES.txt` too (CI checks them).
- **Platform pins move together** (SDK commit, vendored schema, provisioning copy, mount contract mirror,
  contract links in the project `AGENTS.md`). Follow the generated project's `update-platform-sdk` skill,
  applied here.
- **Keep the three templates aligned.** Rust, TypeScript (Bun) and Python share the frontend, manifest,
  release tools (`tools/release.sh`, `tools/release.py`, `tests/install.sh`, `tests/withhold.sh`, `tests/install-browser.mjs`),
  packaging tool, test fixtures, workflows, skills and most of `AGENTS.md`. Port shared changes to the
  others. `tools/shared.sha256` lists the files that are the same in all three, byte for byte, and is itself the same in
  all three. After a change to one of them, run `bash tools/shared.sh update`, copy the file and the list to the other two
  templates, and compare with `bash tools/shared.sh compare PATH_TO_THE_OTHER`.
- Everything runs in pinned containers; pin images by digest and Actions by commit SHA.
- **The release path is proven only in CI.** Template CI builds both kinds' release images, runs
  `tools/release.sh dry-run` and installs the result on the pinned platform (`tests/install.sh`, CI only, about an
  hour per job when the platform image cache is cold). Moving the platform pin changes what that job installs.
- License: Apache-2.0. No Claude, Anthropic or other tool attribution in commits, files or PRs.
- Sign off commits (`git commit -s`); DCO and History checks are required on `main`.

## Layout

| Path | Purpose |
| --- | --- |
| `cookiecutter.json` | Prompts, derived values and `_copy_without_render` |
| `hooks/pre_gen_project.py` | Refuses identifiers the Registry would reject |
| `hooks/post_gen_project.py` | Installs the chosen license, removes the frontend for `kind=provider` and the files of examples that were not chosen, prints next steps |
| `{{cookiecutter.plugin_slug}}/` | The generated plugin project |
| `tools/check-template.sh` | Render checks (default, awkward and invalid answers, provider, examples), and that shared files are unchanged |
| `test-receiver/` | Tests only: builds a signed receiver of email with faults from this template, for Mail's tests |
| `tools/shared.sh`, `tools/shared.sha256` | The files that all three templates share, and their check |
| `tools/generated.sh` | CI: commit a rendered project so its release tools can run |
| `.github/workflows/template.yml` | Render checks, the generated suite, release images, release dry run and install, on both architectures |
| `.github/workflows/compat-latest.yml` | Weekly: both kinds against the latest platform (`tests/compat.sh latest`) |
