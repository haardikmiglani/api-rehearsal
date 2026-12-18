import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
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
