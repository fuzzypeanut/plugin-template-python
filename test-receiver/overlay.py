"""Turn a project generated with example=provides-service into the test receiver. Run by build.sh in the Python container.

Usage: overlay.py PROJECT IMAGE_REPOSITORY [SUBMISSION_CONTRACT]
Each anchor must be there exactly once, so a change of the template that this no longer fits fails here.
"""
import json
from pathlib import Path
import shutil
import sys

project, repository = Path(sys.argv[1]), sys.argv[2]
files = Path(__file__).with_name("files")


def change(name, *edits):
    path = project / name
    text = path.read_text()
    for old, new in edits:
        if text.count(old) != 1:
            sys.exit(f"ERROR: {name} has {text.count(old)} places for: {old!r}")
        text = text.replace(old, new)
    path.write_text(text)


shutil.copy(files / "faulty_receiver.py", project / "backend/src/fp_plugin_api")
shutil.copy(files / "0003_test_receiver.sql", project / "backend/migrations")
shutil.copy(files / "receiver.py", project / "tests")

change("backend/src/fp_plugin_api/main.py",
       ("import greeting, mail_receiver\n", "import faulty_receiver, greeting, mail_receiver\n"),
       ('/destinations", mail_receiver.destinations', '/destinations", faulty_receiver.destinations'),
       ("mail_receiver.destination,", "faulty_receiver.destination,"),
       ("mail_receiver.check,", "faulty_receiver.check,"),
       ("mail_receiver.deliver, methods=[\"POST\"]),\n",
        'faulty_receiver.deliver, methods=["POST"]),\n'
        '            Route(PREFIX + "/test/modes", faulty_receiver.modes, methods=["GET"]),\n'
        '            Route(PREFIX + "/test/modes/{destination}", faulty_receiver.set_mode, methods=["PUT"]),\n'
        '            Route(PREFIX + "/test/messages/{operation}", faulty_receiver.message, methods=["PUT"]),\n'
        '            Route(PREFIX + "/test/attachments/{attachment}", faulty_receiver.attachment, methods=["PUT"]),\n'
        '            Route(PREFIX + "/test/report", faulty_receiver.report, methods=["GET"]),\n'),
       ("        try:\n            yield\n        finally:\n",
        "        worker = asyncio.create_task(faulty_receiver.work(app.state.db, app.state.services))\n"
        "        try:\n            yield\n        finally:\n            worker.cancel()\n"))
change("tests/run.sh",
       ("mail-receiver:use", "mail-receiver:use,test:test"),
       ('docker restart "$project-plugin" >/dev/null\nservices delivered\n',
        'docker restart "$project-plugin" >/dev/null\nservices delivered\n'
        'services() {\n    docker run --rm --network "$project" --user 999:999 -e FP_PLUGIN_ID="$plugin_id" \\\n'
        '        -v "$run/fixtures:/fixtures:ro" -v "$PWD/tests:/tests:ro" "$python" python -B /tests/receiver.py "$@"\n}\n'
        'services receiver\ndocker restart "$project-plugin" >/dev/null\nservices kept\n'))
# The stand-in also knows the submission operations of a mail application, answered as the test chooses.
change("tests/fixtures/authorization.py",
       ("lock = threading.Lock()\n", 'MESSAGES = re.compile(r"POST /messages(/[0-9a-f-]{36}/(cancel|resubmit))?|GET /messages/[0-9a-f-]{36}"\n'
        r'                      r"|PUT /attachments/[0-9a-f-]{36}\?offset=\d+&size=\d+")' "\n"
        "lock = threading.Lock()\n"),
       ("(self.command, target[2]) in CALLABLE)",
        '(self.command, target[2]) in CALLABLE or MESSAGES.fullmatch(self.command + " " + target[2]))'),
       ("    def do_POST(self):\n        self.call(self.read())\n",
        "    def do_POST(self):\n        self.call(self.read())\n\n    def do_PUT(self):\n        self.call(self.read())\n"),
       ("        body = json.loads(data) if data else {}\n",
        '        if self.command == "PUT":\n'
        '            body = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}\n'
        "        else:\n            body = json.loads(data) if data else {}\n"))
# Unlike the example, the receiver accepts attachments, because it reads them back.
change("tests/services.py",
       ('"acceptsAttachments": False}}))', '"acceptsAttachments": True}}))'),
       ('"attachments are refused and not dropped", deliver(message(attachments=attached)),\n'
        '           (422, {"code": "ATTACHMENTS_REJECTED"}))',
        '"attachments are accepted", deliver(message(attachments=attached))[0], 200)'),
       ('"nothing of this was stored", len(records()), before)', '"only that was stored", len(records()), before + 1)'))

path = project / "plugin.json"
manifest = json.loads(path.read_text())
plugin, service = manifest["id"], manifest["services"][0]
service["image"]["repository"] = repository
service["resources"]["memoryMiB"] = 256
service["migration"]["targetRevision"] = "0003"
manifest["permissions"]["definitions"].append(
    {"id": plugin + ".test", "description": "Choose the faults of this test receiver and read what it received"})
manifest["permissions"]["requests"].append({"id": plugin + ".test", "optional": False})
route = next(item for item in manifest["registrations"]["routes"] if item["id"] == "api")
manifest["registrations"]["routes"].append(
    {**route, "id": "test", "prefix": route["prefix"] + "/test", "permission": plugin + ".test",
     "contract": {**route["contract"], "path": "/test.openapi.json"}})
if len(sys.argv) > 3:  # A mail application's capability: its contract names the ID and the version.
    contract = Path(sys.argv[3]).read_bytes()
    info = json.loads(contract)["info"]
    major = int(info["version"].split(".")[0])
    (project / "submission.openapi.json").write_bytes(contract)
    manifest["capabilities"]["consumed"].append({
        "id": info["title"], "range": f">={major}.0.0 <{major + 1}.0.0", "optional": True, "providers": "one",
        "contract": {**route["contract"], "path": "/submission.openapi.json"}})
path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

answer = {"200": {"description": "Done"}, "400": {"description": "Invalid"}, "403": {"description": "Not allowed"}}
security = [{"delegation": []}]
prefix = route["prefix"] + "/test"
(project / "test.openapi.json").write_text(json.dumps({
    "openapi": "3.1.0", "info": {"title": "Test receiver", "version": "1.0.0", "description": "For tests only."},
    "paths": {
        prefix + "/modes": {"get": {"operationId": "readModes", "security": security, "responses": answer}},
        prefix + "/modes/{destination}": {"put": {
            "operationId": "setMode", "security": security, "responses": answer,
            "parameters": [{"name": "destination", "in": "path", "required": True, "schema": {"type": "string"}}]}},
        prefix + "/messages/{operation}": {"put": {
            "operationId": "message", "security": security, "responses": answer,
            "parameters": [{"name": "operation", "in": "path", "required": True, "schema": {"type": "string"}}]}},
        prefix + "/attachments/{attachment}": {"put": {
            "operationId": "uploadPart", "security": security, "responses": answer,
            "parameters": [{"name": "attachment", "in": "path", "required": True, "schema": {"type": "string"}}]}},
        prefix + "/report": {"get": {"operationId": "readReport", "security": security, "responses": answer}}},
    "components": {"securitySchemes": {"delegation": {"type": "http", "scheme": "bearer"}}}}, indent=2) + "\n")
