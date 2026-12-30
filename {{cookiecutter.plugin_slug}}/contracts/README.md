# Platform contracts (vendored)

Byte-identical copies of FuzzyPeanut platform contracts this plugin builds against, taken from
github.com/fuzzypeanut/fuzzypeanut at commit `0a658123b8d46d0399fb6b19a85bc61f9caeb90d`:

| File | Upstream path |
| --- | --- |
| `plugin-manifest.schema.json` | `contracts/plugin-manifest.schema.json` |
{%- if cookiecutter.example != "none" %}
| `fp.mail.receiver-1.0.0.openapi.json` | `contracts/services/fp.mail.receiver-1.0.0.openapi.json` |
{%- endif %}

Never edit these files. To move to a newer platform revision, follow the `update-platform-sdk` skill: it
updates the SDK pin, these copies and this table together.
