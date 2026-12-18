# {{ cookiecutter.plugin_name }}

{{ cookiecutter.description }}

{% if cookiecutter.kind == "provider" -%}
`{{ cookiecutter.plugin_id }}` is a [FuzzyPeanut](https://github.com/fuzzypeanut/fuzzypeanut) capability
provider with a Python backend. It serves the versioned `{{ cookiecutter.plugin_id }}.greetings` capability
to other plugins and has no user interface of its own. It was created from the
[FuzzyPeanut Python plugin template](https://github.com/fuzzypeanut/plugin-template-python) with the provider
option.
{%- else -%}
`{{ cookiecutter.plugin_id }}` is a [FuzzyPeanut](https://github.com/fuzzypeanut/fuzzypeanut) plugin with
a Python backend and a Svelte frontend module. It was created from the
[FuzzyPeanut Python plugin template](https://github.com/fuzzypeanut/plugin-template-python).
{%- endif %}

## Develop

You need Docker, bash and git. Everything else runs in pinned containers.

```bash
bash tests/run.sh        # unit tests, images, service test against real PostgreSQL, packaging and schema checks
bash tests/compat.sh     # compatibility with the platform pinned in compat/suite.json
```

Read [AGENTS.md](AGENTS.md) before changing code. It covers the platform contracts, security rules and
repository layout. Coding agents load it automatically (Claude Code through [CLAUDE.md](CLAUDE.md)), and
task guides live in [.claude/skills](.claude/skills).

## Platform compatibility

CI qualifies every change against the platform pinned in [compat/suite.json](compat/suite.json), and a
weekly run qualifies against the latest platform. Every compatibility bug becomes a regression test under
`tests/compat/`, here and in every other repository involved. See [compat/README.md](compat/README.md).

## Protect `main`

Once the repository exists on GitHub, an administrator runs `bash tools/protect-main.sh OWNER/REPOSITORY`.
It requires pull requests and the DCO, public-history, test (both architectures), license and pinned
compatibility checks, enforced for administrators, and forbids force pushes and deletion of `main`.

## Release

1. Create a publisher key once: `bash tools/package.sh keygen --key publisher.key --public-key publisher.pub`.
   Store `publisher.key` as the `FP_PUBLISHER_KEY` repository secret, then delete the local copy. Give
   operators the printed raw public key for the `{{ cookiecutter.publisher }}` namespace.
2. Push a tag: `git tag -s v0.1.0 -m v0.1.0 && git push origin v0.1.0`. The Release workflow builds AMD64
   and ARM64 images, signs the package and publishes it as a GitHub release.
3. Make the GHCR image package public so installations can pull it.

Installing a released package into a FuzzyPeanut suite needs the platform's source-based installation,
which is still in development.

## License

{{ cookiecutter.license }}. See [LICENSE](LICENSE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
