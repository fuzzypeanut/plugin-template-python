# Platform contracts (vendored)

Byte-identical copies of FuzzyPeanut platform contracts this plugin builds against, taken from
github.com/fuzzypeanut/fuzzypeanut at commit `1822f7bc9ec8e595ec6e777a2f21117f8263ef31`:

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
