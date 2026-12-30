# Platform contracts (vendored)

Byte-identical copies of FuzzyPeanut platform contracts this plugin builds against, taken from
github.com/fuzzypeanut/fuzzypeanut at commit `98bf96927f0feab4becd21fb5baf5f6b9b1f8a61`:

| File | Upstream path |
| --- | --- |
| `plugin-manifest.schema.json` | `contracts/plugin-manifest.schema.json` |
{%- if cookiecutter.example != "none" %}
| `fp.mail.receiver-1.0.0.openapi.json` | `contracts/services/fp.mail.receiver-1.0.0.openapi.json` |
{%- endif %}
{%- if cookiecutter.example == "provides-service" %}
| `conformance/mail_receiver.py` | `contracts/services/conformance/mail_receiver.py` |
{%- endif %}

Never edit these files. To move to a newer platform revision, follow the `update-platform-sdk` skill: it
updates the SDK pin, these copies and this table together.
