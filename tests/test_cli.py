"""CLI flags, exit codes, and output modes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import FAKE_PLACEHOLDER, FAKE_SECRET, run_module, write


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_help_and_version(self):
        help_result = run_module(["--help"], cwd=self.cwd)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--from-env", help_result.stdout)
        self.assertIn("--json", help_result.stdout)
        version = run_module(["--version"], cwd=self.cwd)
        self.assertEqual(version.returncode, 0)
        self.assertIn("envguard", version.stdout)

    def test_default_paths_success(self):
        write(self.cwd / ".env.example", "API_KEY=\n")
        write(self.cwd / ".env", f"API_KEY={FAKE_SECRET}\n")
        result = run_module([], cwd=self.cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("matches", result.stdout)
        self.assertNotIn(FAKE_SECRET, result.stdout)
        self.assertNotIn(FAKE_SECRET, result.stderr)

    def test_custom_paths(self):
        write(self.cwd / "config" / "example", "API_KEY=\n")
        write(self.cwd / "config" / "actual", f"API_KEY={FAKE_SECRET}\n")
        result = run_module(
            ["--example", "config/example", "--env", "config/actual"],
            cwd=self.cwd,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_problems_exit_1_and_name_keys(self):
        write(
            self.cwd / ".env.example",
            "API_KEY=\nDATABASE_URL=" + FAKE_PLACEHOLDER + "\n",
        )
        write(self.cwd / ".env", "DATABASE_URL=" + FAKE_PLACEHOLDER + "\n")
        result = run_module(["--no-color"], cwd=self.cwd)
        self.assertEqual(result.returncode, 1)
        self.assertIn("API_KEY", result.stdout)
        self.assertIn("missing", result.stdout)
        self.assertIn("placeholder", result.stdout)
        self.assertNotIn(FAKE_PLACEHOLDER, result.stdout)

    def test_warnings_do_not_fail_unless_strict(self):
        write(self.cwd / ".env.example", "API_KEY=\n")
        write(self.cwd / ".env", f"API_KEY={FAKE_SECRET}\nEXTRA_FLAG=1\n")
        warn = run_module(["--no-color"], cwd=self.cwd)
        self.assertEqual(warn.returncode, 0, warn.stdout)
        self.assertIn("EXTRA_FLAG", warn.stdout)
        self.assertIn("warning", warn.stdout.lower())
        strict = run_module(["--strict", "--no-color"], cwd=self.cwd)
        self.assertEqual(strict.returncode, 1)
        self.assertIn("EXTRA_FLAG", strict.stdout)

    def test_json_mode(self):
        write(self.cwd / ".env.example", "API_KEY=\n")
        write(self.cwd / ".env", "OTHER=1\n")
        result = run_module(["--json"], cwd=self.cwd)
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["exit_code"], 1)
        keys = {item["key"] for item in payload["findings"]}
        self.assertIn("API_KEY", keys)
        self.assertIn("OTHER", keys)
        self.assertEqual(result.stderr, "")

    def test_missing_file_exit_2(self):
        write(self.cwd / ".env.example", "API_KEY=\n")
        result = run_module([], cwd=self.cwd)
        self.assertEqual(result.returncode, 2)
        self.assertIn("file not found", result.stderr)
        json_result = run_module(["--json"], cwd=self.cwd)
        self.assertEqual(json_result.returncode, 2)
        payload = json.loads(json_result.stdout)
        self.assertEqual(payload["exit_code"], 2)
        self.assertIn("file not found", payload["error"])

    def test_from_env_uses_process_environment(self):
        write(self.cwd / ".env.example", "API_KEY=\nPORT=\n")
        result = run_module(
            ["--from-env", "--json"],
            cwd=self.cwd,
            extra_env={"API_KEY": FAKE_SECRET, "PORT": "8080"},
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["source"], "process")
        self.assertNotIn(FAKE_SECRET, result.stdout)

    def test_from_env_and_custom_env_are_rejected(self):
        write(self.cwd / ".env.example", "API_KEY=\n")
        result = run_module(["--from-env", "--env", "custom.env"], cwd=self.cwd)
        self.assertEqual(result.returncode, 2)
        self.assertIn("either --from-env or --env", result.stderr)

    def test_crlf_files(self):
        write(self.cwd / ".env.example", "API_KEY=\nPORT=\n", newline="\r\n")
        write(
            self.cwd / ".env",
            f"API_KEY={FAKE_SECRET}\nPORT=8080\n",
            newline="\r\n",
        )
        result = run_module(["--no-color"], cwd=self.cwd)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
