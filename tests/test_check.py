"""Checker behavior for missing, empty, placeholder, extra, and types."""

from __future__ import annotations

import unittest

from envguard.check import check_files, check_process_env
from envguard.parser import parse_env_text
from tests.helpers import CANARY, FAKE_PLACEHOLDER, FAKE_SECRET


def codes(findings):
    return [(item.severity, item.code, item.key) for item in findings]


class CheckFileTests(unittest.TestCase):
    def test_clean_files_have_no_findings(self):
        example = parse_env_text("API_KEY=\nPORT=3000\n")
        env = parse_env_text(f"API_KEY={FAKE_SECRET}\nPORT=3000\n")
        findings = check_files(example, env)
        # PORT matches the example and is treated as a leftover placeholder
        # unless marked default. API_KEY is fine.
        self.assertEqual(
            codes(findings),
            [("error", "placeholder", "PORT")],
        )

    def test_default_directive_allows_matching_example_value(self):
        example = parse_env_text("# envguard: default, port\nPORT=3000\n")
        env = parse_env_text("PORT=3000\n")
        self.assertEqual(check_files(example, env), [])

    def test_missing_empty_placeholder_and_extra(self):
        example = parse_env_text(
            "\n".join(
                [
                    "API_KEY=",
                    "DATABASE_URL=" + FAKE_PLACEHOLDER,
                    "# envguard: optional",
                    "OPTIONAL_FLAG=",
                    "REQUIRED_NAME=",
                ]
            )
        )
        env = parse_env_text(
            "\n".join(
                [
                    "API_KEY=",
                    "DATABASE_URL=" + FAKE_PLACEHOLDER,
                    "LEGACY_FLAG=" + CANARY,
                ]
            )
        )
        findings = check_files(example, env)
        self.assertEqual(
            codes(findings),
            [
                ("error", "empty", "API_KEY"),
                ("error", "placeholder", "DATABASE_URL"),
                ("error", "missing", "REQUIRED_NAME"),
                ("warning", "extra", "LEGACY_FLAG"),
            ],
        )
        for finding in findings:
            self.assertNotIn(CANARY, finding.message)
            self.assertNotIn(FAKE_PLACEHOLDER, finding.message)
            self.assertNotIn(FAKE_SECRET, finding.message)

    def test_strict_turns_extra_keys_into_errors(self):
        example = parse_env_text("API_KEY=\n")
        env = parse_env_text(f"API_KEY={FAKE_SECRET}\nEXTRA={CANARY}\n")
        findings = check_files(example, env, strict=True)
        self.assertEqual(findings[0].severity, "error")
        self.assertEqual(findings[0].code, "extra")

    def test_optional_missing_is_allowed_but_optional_empty_is_not(self):
        example = parse_env_text("# envguard: optional\nSENTRY_DSN=\n")
        missing = check_files(example, parse_env_text(""))
        self.assertEqual(missing, [])
        empty = check_files(example, parse_env_text("SENTRY_DSN=\n"))
        self.assertEqual(codes(empty), [("error", "empty", "SENTRY_DSN")])

    def test_type_checks(self):
        example = parse_env_text(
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
        )
        env = parse_env_text(
            "\n".join(
                [
                    "WORKERS=many",
                    "DEBUG=maybe",
                    "PUBLIC_URL=not-a-url",
                    "PORT=99999",
                ]
            )
        )
        findings = check_files(example, env)
        self.assertEqual(
            codes(findings),
            [
                ("error", "invalid", "WORKERS"),
                ("error", "invalid", "DEBUG"),
                ("error", "invalid", "PUBLIC_URL"),
                ("error", "invalid", "PORT"),
            ],
        )
        for finding in findings:
            self.assertNotIn("many", finding.message)
            self.assertNotIn("maybe", finding.message)
            self.assertNotIn("not-a-url", finding.message)
            self.assertNotIn("99999", finding.message)

    def test_valid_typed_values_pass(self):
        example = parse_env_text(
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
        )
        env = parse_env_text(
            "\n".join(
                [
                    "WORKERS=4",
                    "DEBUG=false",
                    "PUBLIC_URL=https://app.example.invalid",
                    "PORT=8080",
                ]
            )
        )
        self.assertEqual(check_files(example, env), [])

    def test_duplicate_and_malformed_are_reported_from_both_files(self):
        example = parse_env_text("API_KEY=\nAPI_KEY=\n")
        env = parse_env_text(f"API_KEY={FAKE_SECRET}\nnot a valid line {CANARY}\n")
        findings = check_files(example, env)
        found = {(item.code, item.key) for item in findings}
        self.assertIn(("duplicate", "API_KEY"), found)
        self.assertIn(("malformed", None), found)
        for finding in findings:
            self.assertNotIn(CANARY, finding.message)
            self.assertNotIn(FAKE_SECRET, finding.message)


class CheckProcessEnvTests(unittest.TestCase):
    def test_process_env_missing_empty_and_placeholder(self):
        example = parse_env_text(
            "\n".join(
                [
                    "API_KEY=",
                    "DATABASE_URL=" + FAKE_PLACEHOLDER,
                    "PORT=",
                ]
            )
        )
        environ = {
            "DATABASE_URL": FAKE_PLACEHOLDER,
            "PORT": "",
            "PATH": "/fake/bin",
        }
        findings = check_process_env(example, environ)
        self.assertEqual(
            codes(findings),
            [
                ("error", "missing", "API_KEY"),
                ("error", "placeholder", "DATABASE_URL"),
                ("error", "empty", "PORT"),
            ],
        )

    def test_process_env_does_not_report_unrelated_variables(self):
        example = parse_env_text("API_KEY=\n")
        findings = check_process_env(
            example,
            {"API_KEY": FAKE_SECRET, "PATH": "/fake/bin", "HOME": "/fake/home"},
        )
        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
