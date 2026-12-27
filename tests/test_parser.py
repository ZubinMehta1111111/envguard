"""Parser coverage for common .env syntax."""

from __future__ import annotations

import unittest

from envguard.parser import parse_env_text
from tests.helpers import CANARY


class ParserSyntaxTests(unittest.TestCase):
    def test_blank_lines_and_comments(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    "# leading comment",
                    "",
                    "APP_NAME=demo",
                    "   ",
                    "# trailing comment",
                ]
            )
        )
        self.assertEqual(list(parsed.entries), ["APP_NAME"])
        self.assertEqual(parsed.entries["APP_NAME"].value, "demo")
        self.assertEqual(parsed.issues, [])

    def test_export_prefix(self):
        parsed = parse_env_text("export API_TOKEN=fake-token\n")
        self.assertEqual(parsed.entries["API_TOKEN"].value, "fake-token")
        self.assertEqual(parsed.entries["API_TOKEN"].line, 1)

    def test_single_and_double_quotes(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    'TITLE="hello world"',
                    "NOTE='keep # hash'",
                    'ESCAPED="say \\"hi\\""',
                ]
            )
        )
        self.assertEqual(parsed.entries["TITLE"].value, "hello world")
        self.assertEqual(parsed.entries["NOTE"].value, "keep # hash")
        self.assertEqual(parsed.entries["ESCAPED"].value, 'say "hi"')

    def test_inline_comments(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    "HOST=localhost # local only",
                    "BARE=#just-a-comment",
                    'QUOTED="value # not a comment"',
                    "HASH=abc#def",
                ]
            )
        )
        self.assertEqual(parsed.entries["HOST"].value, "localhost")
        self.assertEqual(parsed.entries["BARE"].value, "")
        self.assertEqual(parsed.entries["QUOTED"].value, "value # not a comment")
        self.assertEqual(parsed.entries["HASH"].value, "abc#def")

    def test_crlf_line_endings(self):
        parsed = parse_env_text("ALPHA=one\r\nBETA=two\r\n")
        self.assertEqual(parsed.entries["ALPHA"].value, "one")
        self.assertEqual(parsed.entries["BETA"].value, "two")
        self.assertEqual(parsed.entries["BETA"].line, 2)

    def test_spaces_around_equals(self):
        parsed = parse_env_text("  KEY = value \n")
        self.assertEqual(parsed.entries["KEY"].value, "value")

    def test_malformed_lines_do_not_store_raw_text_in_issues(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    "NO_EQUALS_HERE_" + CANARY,
                    "=" + CANARY,
                    'BROKEN="unclosed ' + CANARY,
                    "123BAD=" + CANARY,
                    "GOOD=ok",
                ]
            )
        )
        codes = [issue.code for issue in parsed.issues]
        self.assertEqual(codes.count("malformed"), 4)
        for issue in parsed.issues:
            blob = f"{issue.code} {issue.key} {issue.detail} {issue.line}"
            self.assertNotIn(CANARY, blob)
        self.assertIn("GOOD", parsed.entries)

    def test_duplicate_keys_keep_last_value_and_record_lines(self):
        parsed = parse_env_text("PORT=1\nPORT=2\n")
        self.assertEqual(parsed.entries["PORT"].value, "2")
        self.assertEqual(parsed.duplicates["PORT"], [1, 2])
        self.assertEqual(parsed.issues[0].code, "duplicate")
        self.assertEqual(parsed.issues[0].key, "PORT")

    def test_example_directives_above_and_inline(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    "# envguard: optional",
                    "SENTRY_DSN=",
                    "",
                    "# envguard: port",
                    "PORT=3000",
                    "DEBUG=false # envguard: boolean default",
                ]
            )
        )
        self.assertEqual(parsed.entries["SENTRY_DSN"].directives, ("optional",))
        self.assertEqual(parsed.entries["PORT"].directives, ("port",))
        self.assertIn("boolean", parsed.entries["DEBUG"].directives)
        self.assertIn("default", parsed.entries["DEBUG"].directives)

    def test_unknown_and_conflicting_directives(self):
        parsed = parse_env_text(
            "\n".join(
                [
                    "# envguard: required optional",
                    "FLAG=1",
                    "# envguard: integer boolean",
                    "COUNT=2",
                    "# envguard: mystery",
                    "NAME=demo",
                ]
            )
        )
        codes = {issue.code for issue in parsed.issues}
        self.assertIn("directive_conflict", codes)
        self.assertIn("unknown_directive", codes)

    def test_utf8_values_are_parsed(self):
        parsed = parse_env_text("GREETING=café\n")
        self.assertEqual(parsed.entries["GREETING"].value, "café")


if __name__ == "__main__":
    unittest.main()
