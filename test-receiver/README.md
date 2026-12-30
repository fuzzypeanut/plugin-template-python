# Test receiver for email

For tests only. `build.sh` makes a signed plugin that receives email through `fp.mail.receiver` 1.0.0, from this template
with `example=provides-service`. It adds faults that a test chooses for each destination while the plugin runs. No
generated plugin contains them. Mail's tests for the platform's PRD 0099 use it.

```bash
bash test-receiver/build.sh --out DIR --plugin-id org.example.first --prefix my-run   # prints and writes DIR/receiver.json
```

The options are described in the script. The key pair is made for the run. Run it twice with different plugin IDs and
directories for two receivers side by side; if both have the same publisher, give the second one `--keys` with the
`keys/` directory of the first.

It has the destinations `support` and `engineering`. The routes below `/api/v1/plugins/<plugin id>/test` need the
permission `<plugin id>.test`:

| Request | Meaning |
| --- | --- |
| `GET /modes` | The mode of each destination |
| `PUT /modes/{destination}` | Set all fields: `mode`, `remaining`, `seconds`, `code`, `maxMessageBytes`, `acceptsAttachments` |
| `GET /report` | `attempts` (each verified delivery request with its outcome), `deliveries` (what was stored, with the record as `reference`) and `parts` (size and SHA-256 of what was read back). No content. |

`remaining` is the number of attempts for which the mode holds, and `null` means until it is changed. The two limits hold
in every mode.

| Mode | Effect on a delivery |
| --- | --- |
| `normal` | As the example |
| `drop-after` | Stores it, then breaks the connection in the middle of the answer |
| `drop-before` | Breaks the connection in the same way and stores nothing |
| `slow-before` | Waits `seconds` between the verification and the commit. After 4 seconds it asks for the state of the grant, so a grant withdrawn meanwhile leaves nothing behind. |
| `slow-after` | Waits `seconds` after the commit |
| `busy` | 503 `RECEIVER_BUSY` with `retryAfterSeconds` from `seconds` |
| `reject` | 422 with `code` |
| `gone` | 404 `DESTINATION_GONE`, also for the state, and members do not see the destination |
| `unauthorized-after` | Acts as if the grant had ended between verification and commit: 503 `DESTINATION_UNAVAILABLE`, nothing stored |

After it has accepted a delivery, it reads `text`, `html` and the attachments back with the return direction of the same
grant.

Sending an answer through the mail application is not built yet, because its contract does not exist.

To test the receiver itself: `bash test-receiver/build.sh --out DIR --source-only && bash DIR/project/tests/run.sh`.
