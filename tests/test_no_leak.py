"""Prove variable values never appear in stdout, stderr, or JSON."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from envguard.cli import main
from tests.helpers import (
    CANARY,
    CANARY_TWO,
    FAKE_PLACEHOLDER,
    FAKE_SECRET,
    assert_no_values,
    run_module,
    write,
)


SECRET_VALUES = (
    CANARY,
    CANARY_TWO,
    FAKE_SECRET,
    FAKE_PLACEHOLDER,
    "quoted-" + CANARY,
    "inline-" + CANARY,
)


class NoLeakTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, args, extra_env=None):
        result = run_module(args, cwd=self.cwd, extra_env=extra_env)
        assert_no_values(
            self,
            result.stdout,
            result.stderr,
            values=SECRET_VALUES,
        )
        if "--json" in args and result.stdout.strip():
            payload = json.loads(result.stdout)
            dumped = json.dumps(payload)
            assert_no_values(self, dumped, values=SECRET_VALUES)
            self._assert_json_has_no_value_fields(payload)
        return result

    def _assert_json_has_no_value_fields(self, payload):
        blocked_keys = {"value", "values", "actual", "expected", "secret", "raw"}
        stack = [payload]
        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                for key, val in current.items():
                    self.assertNotIn(key.lower(), blocked_keys)
                    stack.append(val)
            elif isinstance(current, list):
                stack.extend(current)

    def test_success_path_does_not_print_values(self):
        write(self.cwd / ".env.example", "API_KEY=\nTOKEN=\n")
        write(
            self.cwd / ".env",
            f'API_KEY="{CANARY}"\nTOKEN={CANARY_TWO}\n',
        )
        result = self._run(["--no-color"])
        self.assertEqual(result.returncode, 0)
        json_result = self._run(["--json"])
        self.assertEqual(json_result.returncode, 0)

    def test_every_file_failure_path(self):
        cases = []

        # missing key
        cases.append(
            (
                "API_KEY=\nTOKEN=\n",
                f"TOKEN={CANARY}\n",
                [],
            )
        )
        # empty value
        cases.append(
            (
                "API_KEY=\n",
                "API_KEY=\n",
                [],
            )
        )
        # placeholder
        cases.append(
            (
                f"API_KEY={FAKE_PLACEHOLDER}\n",
                f"API_KEY={FAKE_PLACEHOLDER}\n",
                [],
            )
        )
        # duplicate keys whose values are canaries
        cases.append(
            (
                "API_KEY=\n",
                f"API_KEY={CANARY}\nAPI_KEY={CANARY_TWO}\n",
                [],
            )
        )
        # extra key
        cases.append(
            (
                "API_KEY=\n",
                f"API_KEY={FAKE_SECRET}\nEXTRA={CANARY}\n",
                [],
            )
        )
        # extra key in strict mode
        cases.append(
            (
                "API_KEY=\n",
                f"API_KEY={FAKE_SECRET}\nEXTRA={CANARY}\n",
                ["--strict"],
            )
        )
        # malformed lines that contain the canary as the whole line or value
        cases.append(
            (
                "API_KEY=\n",
                "\n".join(
                    [
                        f"API_KEY={FAKE_SECRET}",
                        CANARY,
                        f'BROKEN="{CANARY}',
                        f"={CANARY_TWO}",
                        f"123={CANARY}",
                    ]
                )
                + "\n",
                [],
            )
        )
        # invalid types; the invalid values themselves are canaries
        cases.append(
            (
                "\n".join(
                    [
                        "# envguard: integer",
                        "WORKERS=",
                        "# envguard: boolean",
                        "DEBUG=",
                        "# envguard: url",
                        "PUBLIC_URL=",
                        "# envguard: port",
                        "PORT=",
                    ]
                )
                + "\n",
                "\n".join(
                    [
                        f"WORKERS={CANARY}",
                        f"DEBUG={CANARY}",
                        f"PUBLIC_URL={CANARY}",
                        f"PORT={CANARY}",
                    ]
                )
                + "\n",
                [],
            )
        )
        # quoted placeholder and inline comment with canary in the comment
        cases.append(
            (
                f'API_KEY="{FAKE_PLACEHOLDER}"\n',
                f'API_KEY="{FAKE_PLACEHOLDER}" # {CANARY}\n',
                [],
            )
        )
        # unknown directive that tries to smuggle a canary
        cases.append(
            (
                f"# envguard: {CANARY}\nAPI_KEY=\n",
                f"API_KEY={FAKE_SECRET}\n",
                [],
            )
        )
        # example file itself is malformed with a canary on the line
        cases.append(
            (
                f"API_KEY=\n{CANARY}\n",
                f"API_KEY={FAKE_SECRET}\n",
                [],
            )
        )

        for example, env, extra_args in cases:
            with self.subTest(example=example, env=env, extra=extra_args):
                write(self.cwd / ".env.example", example)
                write(self.cwd / ".env", env)
                human = self._run(["--no-color", *extra_args])
                self.assertIn(human.returncode, (0, 1))
                json_result = self._run(["--json", *extra_args])
                self.assertIn(json_result.returncode, (0, 1))

    def test_operational_failures_do_not_leak(self):
        write(self.cwd / ".env.example", f"API_KEY={FAKE_PLACEHOLDER}\n")
        # missing .env
        missing = self._run(["--no-color"])
        self.assertEqual(missing.returncode, 2)
        missing_json = self._run(["--json"])
        self.assertEqual(missing_json.returncode, 2)

        # .env is a directory
        (self.cwd / ".env").mkdir()
        directory = self._run(["--json"])
        self.assertEqual(directory.returncode, 2)
        (self.cwd / ".env").rmdir()

        # invalid UTF-8 with canary bytes nearby
        (self.cwd / ".env").write_bytes(b"API_KEY=" + CANARY.encode("ascii") + b"\xff\n")
        bad_utf = self._run(["--json"])
        self.assertEqual(bad_utf.returncode, 2)

        # missing example
        (self.cwd / ".env.example").unlink()
        write(self.cwd / ".env", f"API_KEY={CANARY}\n")
        missing_example = self._run(["--json"])
        self.assertEqual(missing_example.returncode, 2)

    def test_from_env_failure_paths_do_not_leak(self):
        write(
            self.cwd / ".env.example",
            "\n".join(
                [
                    "API_KEY=",
                    f"DATABASE_URL={FAKE_PLACEHOLDER}",
                    "# envguard: integer",
                    "WORKERS=",
                    "PORT=",
                ]
            )
            + "\n",
        )
        extra = {
            "API_KEY": "",
            "DATABASE_URL": FAKE_PLACEHOLDER,
            "WORKERS": CANARY,
            "PORT": CANARY_TWO,
        }
        human = self._run(["--from-env", "--no-color"], extra_env=extra)
        self.assertEqual(human.returncode, 1)
        json_result = self._run(["--from-env", "--json"], extra_env=extra)
        self.assertEqual(json_result.returncode, 1)

        missing = self._run(
            ["--from-env", "--json"],
            extra_env={"DATABASE_URL": FAKE_SECRET},
        )
        self.assertEqual(missing.returncode, 1)

    def test_inprocess_main_does_not_leak(self):
        write(self.cwd / ".env.example", f"API_KEY={FAKE_PLACEHOLDER}\n")
        write(self.cwd / ".env", f"API_KEY={CANARY}\nBROKEN {CANARY_TWO}\n")
        stdout = tempfile.TemporaryFile(mode="w+")
        stderr = tempfile.TemporaryFile(mode="w+")
        import os
        import sys

        old_cwd = os.getcwd()
        old_out, old_err = sys.stdout, sys.stderr
        try:
            os.chdir(self.cwd)
            sys.stdout = stdout
            sys.stderr = stderr
            code = main(["--json"])
        finally:
            sys.stdout = old_out
            sys.stderr = old_err
            os.chdir(old_cwd)
        stdout.seek(0)
        stderr.seek(0)
        out_text = stdout.read()
        err_text = stderr.read()
        stdout.close()
        stderr.close()
        self.assertEqual(code, 1)
        assert_no_values(self, out_text, err_text, values=SECRET_VALUES)


if __name__ == "__main__":
    unittest.main()
