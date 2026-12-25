import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree
from zipfile import ZipFile

from scripts import runner
from scripts.build import build, validate

ROOT = Path(__file__).resolve().parents[1]


def plan():
    return json.loads((ROOT / "example.json").read_text())


class RunnerTests(unittest.TestCase):
    def setUp(self):
        runner.PLAN = plan()
        self.step = runner.PLAN["steps"][0]

    def test_bad_plans_fail_before_packaging(self):
        for change in [{"path": "//other"}, {"headers": {"connection": "close"}},
                       {"headers": {"Authorization": "Bearer secret"}},
                       {"headers": {"Accept": "a", "accept": "b"}},
                       {"headers": {"X-Test": "\r\nBad: yes"}}, {"types": {"id": "float"}},
                       {"path": "/${later}"}, {"status": True}, {"typo": 1}]:
            sample = plan()
            sample["steps"][0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Step 1"):
                validate(sample)

    def test_type_and_value_mismatches(self):
        for assertion in [{"equals": {"a.0": True}}, {"types": {"a.0": "boolean"}},
                          {"types": {"a.3": "integer"}}, {"equals": {"a.-1": 1}}]:
            with self.subTest(assertion=assertion), self.assertRaisesRegex(ValueError, "a\\."):
                runner.compare({"a": [1]}, assertion)
        runner.compare({"a": None}, {"types": {"a": "null"}})

    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_timeout_write_never_retries_and_dependents_skip(self, connection):
        self.step["method"] = "POST"
        runner.PLAN["steps"].pop()
        connection.return_value.request.side_effect = TimeoutError()
        rows = runner.run("https://example.org", {}, timeout=2, retries=3)
        self.assertEqual([r["state"] for r in rows], ["Failed", "Skipped"])
        self.assertIn("timeout", rows[0]["detail"])
        connection.assert_called_once_with("example.org", timeout=2)
        connection.return_value.close.assert_called_once()

    @patch("scripts.runner.time.sleep")
    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_retry_header_redaction_and_no_capture_leaks(self, connection, sleep):
        runner.PLAN["steps"] = [self.step]
        self.step["headers"] = {"Authorization": "Bearer ${TOKEN}"}
        response = MagicMock(status=200, version=11, reason="OK")
        response.read.return_value = b'{"items":[{"id":"A17"}]}'
        response.getheaders.return_value = [("Set-Cookie", "private")]
        connection.return_value.getresponse.side_effect = [MagicMock(status=503), response]
        values = {"TOKEN": "secret-value"}
        row = runner.run("https://example.org", values, retries=1)[0]
        self.assertEqual((row["state"], row["attempts"]), ("Passed", 2))
        self.assertNotIn("id", values)
        self.assertNotIn("private", str(row))
        self.assertNotIn("secret-value", str(row))

    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_injected_header_after_expansion(self, connection):
        self.step["headers"] = {"X-Test": "${TOKEN}"}
        runner.PLAN["steps"] = [self.step]
        row = runner.run("https://example.org", {"TOKEN": "one\nInjected: two"})[0]
        self.assertEqual(row["state"], "Failed")
        connection.assert_not_called()

    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_captures_are_sent_as_json_values_and_null_stops_the_flow(self, connection):
        response = MagicMock(status=200, version=11, reason="OK")
        response.read.return_value = b'{"id":null,"list":[1],"on":true,"n":7}'
        response.getheaders.return_value = []
        connection.return_value.getresponse.return_value = response
        step = dict(name="a", method="GET", path="/a", status=200)
        for bad in ("id", "list"):
            runner.PLAN["steps"] = [dict(step, save={"id": bad}), dict(step, path="/items/${id}")]
            rows = runner.run("https://example.org", {})
            self.assertEqual([r["state"] for r in rows], ["Failed", "Skipped"])
            self.assertIn("cannot be saved", rows[0]["detail"])
        runner.PLAN["steps"] = [dict(step, save={"on": "on", "n": "n"}), dict(step, path="/items?on=${on}&n=${n}")]
        rows = runner.run("https://example.org", {})
        self.assertIn("GET /items?on=true&n=7 ", rows[1]["request"])

    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_escaped_secret_stays_hidden_in_a_json_body(self, connection):
        response = MagicMock(status=200, version=11, reason="OK")
        response.read.return_value = b"{}"
        response.getheaders.return_value = []
        connection.return_value.getresponse.return_value = response
        runner.PLAN["steps"] = [dict(name="a", method="POST", path="/login", status=200, json={"k": "${API_KEY}"})]
        row = runner.run("https://example.org", {"API_KEY": 'p"w\\9'})[0]
        self.assertEqual(row["state"], "Passed")
        self.assertIn('{"k": "[hidden]"}', row["request"])

    def test_deterministic_kit_and_headless_check(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = plan()
            sample["env"] = ["TEST_TOKEN"]
            sample["steps"][0]["headers"] = {"X-Api-Key": "${TEST_TOKEN}"}
            for name in ("a.zip", "b.zip"):
                build(sample, root / name)
            self.assertEqual((root / "a.zip").read_bytes(), (root / "b.zip").read_bytes())
            with ZipFile(root / "a.zip") as z:
                z.extractall(root)
            result = subprocess.run([sys.executable, "run.py", "--check", "--json"],
                                    cwd=root, timeout=8, text=True, capture_output=True,
                                    env=dict(os.environ, TEST_TOKEN="demo-secret"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([r["state"] for r in json.loads(result.stdout)], ["Passed"] * 3)
            self.assertNotIn("demo-secret", result.stdout)
            self.assertNotIn("request", result.stdout)

    def test_every_mistake_is_reported_by_name(self):
        sample = plan()
        sample["steps"][0]["pth"] = 1
        sample["steps"][1]["path"] = "/items/${later}"
        del sample["steps"][2]["status"]
        with self.assertRaises(ValueError) as caught:
            validate(sample)
        self.assertRegex(str(caught.exception), r"(?s)Step 1 .*pth.*\nStep 2 .*\$\{later\}.*\nStep 3 .*status")

    def test_plain_http_is_for_this_computer_only(self):
        for origin in ["http://localhost:3000", "http://127.0.0.1", "http://[::1]:8080", "https://api.acme.dev"]:
            validate(dict(plan(), origin=origin))
        for origin in ["http://api.acme.dev", "http://localhost.acme.dev", "http://127.0.0.1@acme.dev", "http://localhost/", "http://user@localhost", "ftp://localhost"]:
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                validate(dict(plan(), origin=origin))

    @patch("scripts.runner.http.client.HTTPSConnection")
    def test_form_is_encoded_and_its_secret_stays_hidden(self, connection):
        response = MagicMock(status=200, version=11, reason="OK")
        response.read.return_value = b"{}"
        response.getheaders.return_value = []
        connection.return_value.getresponse.return_value = response
        step = dict(name="a", method="POST", path="/token", status=200, form={"secret": "${KEY}", "live": True, "n": 2})
        runner.PLAN["steps"] = [step]
        row = runner.run("https://example.org", {"KEY": "p&w/é 1"})[0]
        self.assertEqual(connection.return_value.request.call_args[0][2], "secret=p%26w%2F%C3%A9+1&live=true&n=2")
        self.assertIn("Content-Type: application/x-www-form-urlencoded", row["request"])
        self.assertIn("secret=[hidden]&live=true", row["request"])
        sample = plan()
        for bad in [{"form": {"a": [1]}}, {"form": {"a": 1}, "json": {}}]:
            sample["steps"][0] = dict(plan()["steps"][0], **bad)
            with self.assertRaisesRegex(ValueError, "Step 1"):
                validate(sample)

    def test_patterns_cover_the_whole_value_without_printing_it(self):
        runner.compare({"id": "ord_12"}, {"matches": {"id": r"ord_\d+"}})
        for value in ("ord_12 private", 12, None):
            with self.assertRaisesRegex(ValueError, "id does not match") as caught:
                runner.compare({"id": value}, {"matches": {"id": r"ord_\d+"}})
            self.assertNotIn("private", str(caught.exception))
        sample = plan()
        sample["steps"][0]["matches"] = {"id": "("}
        with self.assertRaisesRegex(ValueError, "regular expression"):
            validate(sample)

    def test_a_saved_token_can_sign_later_requests(self):
        sample = plan()
        sample["steps"][0]["save"] = {"id": "items.0.id", "access_token": "items.0.id"}
        sample["steps"][1]["headers"] = {"Authorization": "Bearer ${access_token}"}
        validate(sample)
        sample["steps"][1]["headers"] = {"Authorization": "Bearer abc"}
        with self.assertRaisesRegex(ValueError, "Step 2.*placeholder"):
            validate(sample)

    def test_env_file_quotes_and_export(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(runner, "__file__", folder + "/run.py"), patch.dict(os.environ, clear=True):
            runner.PLAN["env"] = ["A", "B", "C"]
            Path(folder, ".env").write_text("A=\"one two\"\nexport B='x'\nC=it's\"\n", encoding="utf8")
            self.assertEqual(runner.environment(), {"A": "one two", "B": "x", "C": "it's\""})

    def test_junit_report_and_kit_gitignore(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = plan()
            sample["title"] = "Orders <&> चेक"
            sample["steps"][1]["equals"] = {"stock": 13}
            build(sample, root / "kit.zip")
            with ZipFile(root / "kit.zip") as z:
                z.extractall(root)
            self.assertIn(".env", (root / ".gitignore").read_text())
            run = lambda *args: subprocess.run([sys.executable, "run.py", *args], cwd=root, timeout=20, text=True, capture_output=True)
            self.assertEqual(run("--check", "--junit", "report.xml").returncode, 1)
            suite = ElementTree.parse(root / "report.xml").getroot()
            self.assertEqual((suite.get("name"), suite.get("tests"), suite.get("failures"), suite.get("skipped")), (sample["title"], "3", "1", "0"))
            self.assertIn("expected 13, received 12", suite[1][0].get("message"))
            self.assertNotIn("Field notebook", (root / "report.xml").read_text(encoding="utf8"))
            self.assertEqual(run("--junit", "report.xml").returncode, 2)
            self.assertEqual(run("--check", "--junit", "missing/report.xml").returncode, 2)
