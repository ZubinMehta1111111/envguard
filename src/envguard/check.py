"""Compare a source of values against a parsed .env.example file."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence
from urllib.parse import urlparse

from envguard.parser import KNOWN_TYPES, Entry, ParsedFile

INTEGER_RE = re.compile(r"^-?[0-9]+$")
BOOLEAN_VALUES = frozenset({"true", "false", "1", "0", "yes", "no", "on", "off"})


@dataclass
class Finding:
    """A reportable problem. Messages and fields never include variable values."""

    severity: str
    code: str
    message: str
    key: Optional[str] = None
    env_line: Optional[int] = None
    example_line: Optional[int] = None
    env_lines: Optional[List[int]] = None
    example_lines: Optional[List[int]] = None

    def to_dict(self) -> Dict[str, object]:
        payload: Dict[str, object] = {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "key": self.key,
        }
        if self.env_line is not None:
            payload["env_line"] = self.env_line
        if self.example_line is not None:
            payload["example_line"] = self.example_line
        if self.env_lines:
            payload["env_lines"] = list(self.env_lines)
        if self.example_lines:
            payload["example_lines"] = list(self.example_lines)
        return payload


def check_files(
    example: ParsedFile,
    env: ParsedFile,
    *,
    strict: bool = False,
) -> List[Finding]:
    findings: List[Finding] = []
    findings.extend(_issues_from_parsed(example, source="example"))
    findings.extend(_issues_from_parsed(env, source="env"))
    findings.extend(_compare_entries(example, env.entries, env_lines=True, strict=strict, extra_keys=env.order))
    return findings


def check_process_env(
    example: ParsedFile,
    environ: Mapping[str, str],
    *,
    strict: bool = False,
) -> List[Finding]:
    findings: List[Finding] = []
    findings.extend(_issues_from_parsed(example, source="example"))
    present = {key: Entry(key=key, value=value, line=0) for key, value in environ.items()}
    findings.extend(
        _compare_entries(
            example,
            present,
            env_lines=False,
            strict=strict,
            extra_keys=(),
        )
    )
    return findings


def _issues_from_parsed(parsed: ParsedFile, source: str) -> List[Finding]:
    findings: List[Finding] = []
    label = ".env.example" if source == "example" else ".env"
    for issue in parsed.issues:
        if issue.code == "duplicate" and issue.key:
            lines = parsed.duplicates.get(issue.key, [issue.line])
            findings.append(
                Finding(
                    severity="error",
                    code="duplicate",
                    key=issue.key,
                    message=_duplicate_message(issue.key, label, lines),
                    env_line=lines[0] if source == "env" else None,
                    example_line=lines[0] if source == "example" else None,
                    env_lines=list(lines) if source == "env" else None,
                    example_lines=list(lines) if source == "example" else None,
                )
            )
        elif issue.code == "malformed":
            key_bit = f" for {issue.key}" if issue.key else ""
            findings.append(
                Finding(
                    severity="error",
                    code="malformed",
                    key=issue.key,
                    message=f"malformed line{key_bit} in {label} (line {issue.line})",
                    env_line=issue.line if source == "env" else None,
                    example_line=issue.line if source == "example" else None,
                )
            )
        elif issue.code == "unknown_directive":
            key_bit = f" for {issue.key}" if issue.key else ""
            findings.append(
                Finding(
                    severity="error",
                    code="unknown_directive",
                    key=issue.key,
                    message=(
                        f"unknown envguard directive{key_bit} "
                        f"in {label} (line {issue.line})"
                    ),
                    env_line=issue.line if source == "env" else None,
                    example_line=issue.line if source == "example" else None,
                )
            )
        elif issue.code == "directive_conflict":
            findings.append(
                Finding(
                    severity="error",
                    code="directive_conflict",
                    key=issue.key,
                    message=(
                        f"conflicting envguard directives ({issue.detail}) "
                        f"for {issue.key} in {label} (line {issue.line})"
                    ),
                    env_line=issue.line if source == "env" else None,
                    example_line=issue.line if source == "example" else None,
                )
            )
    return findings


def _duplicate_message(key: str, label: str, lines: Sequence[int]) -> str:
    joined = ", ".join(str(n) for n in lines)
    return f"{key} is duplicated in {label} (lines {joined})"


def _compare_entries(
    example: ParsedFile,
    env_entries: Mapping[str, Entry],
    *,
    env_lines: bool,
    strict: bool,
    extra_keys: Iterable[str],
) -> List[Finding]:
    findings: List[Finding] = []
    example_keys = set(example.entries)

    for key in example.order:
        declared = example.entries[key]
        optional = "optional" in declared.directives
        actual = env_entries.get(key)
        example_line = declared.line

        if actual is None:
            if optional:
                continue
            findings.append(
                Finding(
                    severity="error",
                    code="missing",
                    key=key,
                    example_line=example_line,
                    message=f"{key} is missing (declared in .env.example line {example_line})",
                )
            )
            continue

        env_line = actual.line if env_lines and actual.line else None
        location = _env_location(env_line)

        if actual.value == "":
            findings.append(
                Finding(
                    severity="error",
                    code="empty",
                    key=key,
                    env_line=env_line,
                    example_line=example_line,
                    message=f"{key} is empty{location}",
                )
            )
            continue

        if _is_leftover_placeholder(declared, actual.value):
            findings.append(
                Finding(
                    severity="error",
                    code="placeholder",
                    key=key,
                    env_line=env_line,
                    example_line=example_line,
                    message=(
                        f"{key} is still set to the .env.example placeholder"
                        f"{location}"
                    ),
                )
            )
            continue

        type_name = _declared_type(declared.directives)
        if type_name and not _value_matches_type(actual.value, type_name):
            findings.append(
                Finding(
                    severity="error",
                    code="invalid",
                    key=key,
                    env_line=env_line,
                    example_line=example_line,
                    message=f"{key} is not a valid {type_name}{location}",
                )
            )

    extra_severity = "error" if strict else "warning"
    for key in extra_keys:
        if key in example_keys:
            continue
        entry = env_entries[key]
        env_line = entry.line if env_lines else None
        location = _env_location(env_line)
        findings.append(
            Finding(
                severity=extra_severity,
                code="extra",
                key=key,
                env_line=env_line,
                message=f"{key} is not listed in .env.example{location}",
            )
        )

    return findings


def _env_location(env_line: Optional[int]) -> str:
    if env_line:
        return f" (.env line {env_line})"
    return ""


def _declared_type(directives: Sequence[str]) -> Optional[str]:
    for item in directives:
        if item in KNOWN_TYPES:
            return item
    return None


def _is_leftover_placeholder(declared: Entry, actual_value: str) -> bool:
    if "default" in declared.directives:
        return False
    if declared.value == "":
        return False
    return actual_value == declared.value


def _value_matches_type(value: str, type_name: str) -> bool:
    if type_name == "integer":
        return bool(INTEGER_RE.match(value))
    if type_name == "boolean":
        return value.lower() in BOOLEAN_VALUES
    if type_name == "port":
        if not INTEGER_RE.match(value):
            return False
        number = int(value)
        return 1 <= number <= 65535
    if type_name == "url":
        parsed = urlparse(value)
        return bool(parsed.scheme) and bool(parsed.netloc)
    return True
