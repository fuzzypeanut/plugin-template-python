# {{ cookiecutter.plugin_name }}

{{ cookiecutter.description }}

`{{ cookiecutter.plugin_id }}` is a [FuzzyPeanut](https://github.com/fuzzypeanut/fuzzypeanut) plugin with
a Python backend and a Svelte frontend module. It was created from the
[FuzzyPeanut Python plugin template](https://github.com/fuzzypeanut/plugin-template-python).

## Develop

You need Docker, bash and git. Everything else runs in pinned containers.

```bash
bash tests/run.sh        # unit tests, images, service test against real PostgreSQL, packaging and schema checks
```

Read [AGENTS.md](AGENTS.md) before changing code. It covers the platform contracts, security rules and
repository layout. Coding agents load it automatically (Claude Code through [CLAUDE.md](CLAUDE.md)), and
task guides live in [.claude/skills](.claude/skills).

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
