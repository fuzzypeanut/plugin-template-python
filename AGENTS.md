# Template maintainer instructions

This repository is a cookiecutter template. `{{cookiecutter.plugin_slug}}/` is the generated project; its
`AGENTS.md` is the rulebook for plugin developers and is the most important file here. Keep it accurate.

## Rules for changing the template

- **Both generated variants must pass their own suites** (`kind=application` and `kind=provider`). After any change, run:
  `bash tools/check-template.sh "$OUT" && bash "$OUT/hello-world/tests/run.sh" && bash "$OUT/provider/greeting-provider/tests/run.sh"`. CI runs the same on
  AMD64 and ARM64. Never claim a check passed that you did not run.
- **Jinja awareness.** Cookiecutter renders every file not listed in `_copy_without_render`
  (`cookiecutter.json`). `{{`, `{%` and `{#` start Jinja syntax, so watch for shell `${#var}`, GitHub
  `${{ }}`, Svelte `{#if}` and Python `{{` in f-strings. Put such files in `_copy_without_render`, or
  avoid the sequences. In JSON, render user-supplied strings with `| tojson`.
- **Lockfiles are copied verbatim.** `backend/uv.lock` and `web/package-lock.json` must not depend on
  answers. That is why the backend package is always `fp-plugin-api` and the npm package is always `fp-plugin-web`.
  To change dependencies, edit the manifests in a generated project, regenerate the lockfiles there in the
  pinned containers (`bash tools/uv.sh lock`, `npm install` in the pinned Node image), and copy them back. Then copy back that project's regenerated
  `THIRD_PARTY_LICENSES.md` too (CI checks it).
- **Platform pins move together** (SDK commit, vendored schema, provisioning copy, mount contract mirror,
  contract links in the project `AGENTS.md`). Follow the generated project's `update-platform-sdk` skill,
  applied here.
- **Keep the three templates aligned.** Rust, TypeScript (Bun) and Python share the frontend, manifest,
  packaging tool, test fixtures, workflows, skills and most of `AGENTS.md`. Port shared changes to the
  others.
- Everything runs in pinned containers; pin images by digest and Actions by commit SHA.
- License: Apache-2.0. No Claude, Anthropic or other tool attribution in commits, files or PRs.
- Sign off commits (`git commit -s`); DCO and History checks are required on `main`.

## Layout

| Path | Purpose |
| --- | --- |
| `cookiecutter.json` | Prompts, derived values and `_copy_without_render` |
| `hooks/pre_gen_project.py` | Refuses identifiers the Registry would reject |
| `hooks/post_gen_project.py` | Installs the chosen license, removes the frontend for `kind=provider`, prints next steps |
| `{{cookiecutter.plugin_slug}}/` | The generated plugin project |
| `tools/check-template.sh` | Render checks (default, awkward and invalid answers) |
| `.github/workflows/template.yml` | Render checks and the generated suite on both architectures |
