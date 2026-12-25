import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.build import validate
from scripts.draft import draft

ROOT = Path(__file__).resolve().parents[1]


def spec(**changes):
    document = {
        "openapi": "3.0.3", "info": {"title": "Orders"}, "servers": [{"url": "https://{env}.acme.dev/v1", "variables": {"env": {"default": "sandbox"}}}],
        "security": [{"bearer": []}],
        "components": {
            "securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}, "key": {"type": "apiKey", "in": "header", "name": "X-Shop"}},
            "parameters": {"Page": {"in": "query", "name": "page size", "required": True, "schema": {"type": "integer", "minimum": 5}}},
            "schemas": {
                "Order": {"allOf": [{"$ref": "#/components/schemas/Base"}, {"required": ["total"], "properties": {"total": {"type": "number"}, "note": {"type": "string"}}}]},
                "Base": {"type": "object", "required": ["id", "closed"], "properties": {"id": {"type": "string"}, "closed": {"type": "string", "nullable": True}}},
            },
        },
        "paths": {
            "/orders": {
                "get": {"summary": "List orders", "parameters": [{"$ref": "#/components/parameters/Page"}, {"in": "query", "name": "skip", "schema": {"type": "integer"}}],
                        "responses": {"200": {"description": "ok"}}},
                "post": {"operationId": "createOrder", "security": [{"key": []}],
                         "requestBody": {"content": {"application/json": {"schema": {"type": "object", "required": ["sku", "password"], "properties": {"sku": {"type": "string", "example": "A17"}, "password": {"type": "string", "example": "hunter2"}, "extra": {"type": "string"}}}}}},
                         "responses": {"400": {"description": "bad"}, "201": {"description": "made"}}},
            },
            "/orders/{orderId}": {
                "parameters": [{"in": "path", "name": "orderId", "required": True, "schema": {"type": "string"}}],
                "get": {"security": [], "responses": {"200": {"description": "ok", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Order"}}}}}},
            },
        },
    }
    document.update(changes)
    return json.dumps(document)


class DraftTests(unittest.TestCase):
    def test_openapi_reads_first_and_types_only_for_promised_fields(self):
        plan, notes = draft(spec())
        self.assertEqual((plan["title"], plan["origin"], plan["env"]), ("Orders", "https://sandbox.acme.dev", ["API_TOKEN", "ORDER_ID"]))
        self.assertEqual(plan["steps"], [
            {"name": "List orders", "method": "GET", "path": "/v1/orders?page%20size=5", "status": 200, "headers": {"Authorization": "Bearer ${API_TOKEN}"}},
            {"name": "Get /orders/${ORDER_ID}", "method": "GET", "path": "/v1/orders/${ORDER_ID}", "status": 200, "types": {"id": "string", "total": "number"}},
        ])
        self.assertIn("Left out 1 operations", notes[0])

    def test_openapi_writes_use_examples_and_placeholders(self):
        plan, _ = draft(spec(), writes=True, match="/orders")
        step = plan["steps"][1]
        self.assertEqual((step["method"], step["status"], step["json"]), ("POST", 201, {"sku": "A17", "password": "${PASSWORD}"}))
        self.assertEqual(step["headers"], {"X-Shop": "${X_SHOP}"})
        self.assertNotIn("hunter2", json.dumps(plan))

    def test_swagger_2_and_missing_servers(self):
        old = {"swagger": "2.0", "info": {"title": "Old"}, "host": "api.acme.dev", "basePath": "/v2", "schemes": ["http"], "securityDefinitions": {},
               "paths": {"/a": {"get": {"responses": {"200": {"schema": {"required": ["n"], "properties": {"n": {"type": "integer"}}}}}}}}}
        plan, notes = draft(json.dumps(old))
        self.assertEqual((plan["origin"], plan["steps"][0]["path"], plan["steps"][0]["types"]), ("https://api.acme.dev", "/v2/a", {"n": "integer"}))
        self.assertIn("HTTPS", notes[0])
        plan, notes = draft(spec(servers=[]))
        self.assertEqual(plan["origin"], "https://api.example.com")
        self.assertIn("Replace", notes[0])

    def test_curl_bodies_quotes_and_line_breaks(self):
        plan, notes = draft("""# list
$ curl 'https://api.acme.dev/v1/orders?limit=2&q=a%20b' \\
  -H 'Accept: application/json' -sS
curl -XPOST https://api.acme.dev/v1/orders -H 'Content-Type: application/json' -d '{"sku":"A17","n":[1,2]}' | jq .
curl -G https://api.acme.dev/search -d q=pens -d page=2 && echo done
curl https://api.acme.dev/token --data grant_type=client_credentials --data-urlencode scope=read
""")
        steps = plan["steps"]
        self.assertEqual([(s["method"], s["path"]) for s in steps], [
            ("GET", "/v1/orders?limit=2&q=a%20b"), ("POST", "/v1/orders"), ("GET", "/search?q=pens&page=2"), ("POST", "/token")])
        self.assertEqual(steps[0]["headers"], {"Accept": "application/json"})
        self.assertEqual((steps[1]["json"], steps[3]["form"]), ({"sku": "A17", "n": [1, 2]}, {"grant_type": "client_credentials", "scope": "read"}))
        self.assertNotIn("headers", steps[1])
        self.assertIn("expects 200", notes[0])

    def test_credentials_never_reach_the_plan(self):
        secrets = ["sk" + "-" + "exampleexample1234", "hunter2", "bob:pw", "c00kie", "topsecret", "abc.def.ghi"]
        plan, _ = draft(f"""curl https://{secrets[2]}@api.acme.dev/a?api_key={secrets[0]} -H 'Authorization: Bearer {secrets[5]}' -b 'sid={secrets[3]}'
curl https://api.acme.dev/b -u {secrets[2]} -d client_secret={secrets[4]}
curl https://api.acme.dev/c --json '{{"user":{{"password":"{secrets[1]}"}},"note":"use {secrets[0]}"}}' -H 'X-Shop-Token: {secrets[1]}'""")
        for secret in secrets:
            self.assertNotIn(secret, json.dumps(plan))
        self.assertEqual(plan["steps"][0]["headers"], {"Authorization": "Bearer ${API_TOKEN}", "Cookie": "${COOKIE}"})
        validate(plan)

    def test_unsupported_input_says_what_to_do(self):
        for text, message in [("openapi: 3.0.0\npaths: {}", "YAML"), ("hello", "Found no requests"), ("{}", "OpenAPI 3"),
                              ("curl https://a.dev -F file=@a.png", "multipart"), ("curl https://a.dev -d @body.json", "not read"),
                              ("curl https://a.dev\ncurl https://b.dev", "one address"), ("curl -X", "needs a value"), ("curl -s", "add the URL")]:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                draft(text)

    def test_command_line_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "plan.json"
            run = lambda: subprocess.run([sys.executable, str(ROOT / "scripts/draft.py"), "-", str(out)], input="curl https://api.acme.dev/a",
                                         text=True, capture_output=True, timeout=20)
            first = run()
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn("Nothing was sent", first.stdout)
            self.assertEqual(json.loads(out.read_text(encoding="utf8"))["steps"][0]["path"], "/a")
            self.assertEqual(run().returncode, 2)


if __name__ == "__main__":
    unittest.main()
