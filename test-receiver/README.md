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
| `PUT /messages/{operationId}` | With `--submission`: one request to the mail application, never repeated by itself. See below. |
| `PUT /attachments/{attachmentId}` | With `--submission`: upload one part of an attachment. See below. |
| `GET /report` | `attempts` (each verified delivery request with its outcome), `deliveries` (what was stored, with the record as `reference`) , `parts` (size and SHA-256 of what was read back), `messages` (what was sent, with the last state) and `uploads` (attachments, with size, SHA-256 and the last answer). No content. |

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
| `gone` | 404 `DESTINATION_GONE`, also for the state, and members do not see the destination. A repeat of a stored delivery is still `already-accepted`. |
| `unauthorized-after` | Acts as if the grant had ended between verification and commit: 503 `DESTINATION_UNAVAILABLE`, nothing stored |

After it has accepted a delivery, it reads `text`, `html` and the attachments back with the return direction of the same
grant.

## Sending

`--submission FILE` takes the contract of a mail application's submission capability, for example Mail's
`mail-submission.openapi.json`. The manifest then uses that capability, and an administrator can confirm a grant for a
sender address. `PUT /messages/{operationId}` has exactly these fields:

| Field | Meaning |
| --- | --- |
| `grantId` | The grant for the sender address |
| `action` | `send`, `state`, `cancel` or `resubmit` |
| `content` | For `send` the message without its operationId, for example with `"replyTo": {"deliveryId": "…"}`. For `resubmit` the confirmation. Otherwise `{}`. |

The answer is `{"status", "body"}` as the mail application gave it, or `{"class", "code"}` from the platform. Its `step` names
the request that was answered: `send` first asks for the sender address, so `destination` means that nothing was sent.
Repeat the
request with the same operationId to test that it has one effect.

To send an attachment, upload it first with `PUT /attachments/{attachmentId}` and exactly the fields `grantId`, `size` (the
whole attachment, at most 20971520), `offset` and `length` (this part, at most 2097152). Each request uploads one part, so a
test can also repeat a part or use a wrong offset. The receiver makes the content from the attachmentId: the first
`size` bytes of SHAKE-256 over its text in lowercase. The answer also has the `sha256` of the whole attachment, to
compare with the mail that arrives. Then send a message with
`"attachments": [{"attachmentId": "…", "filename": "a.bin", "mediaType": "application/octet-stream"}]` in `content`.

An attempt in the report has a `conversationId` when its delivery belongs to a conversation in which this receiver sent a
message from the same address through the same application.

To test the receiver itself: `bash test-receiver/build.sh --out DIR --source-only && bash DIR/project/tests/run.sh`.
