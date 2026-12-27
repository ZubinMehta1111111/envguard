"""Format findings for humans or JSON. Output never includes variable values."""

from __future__ import annotations

import json
import os
import sys
from typing import Iterable, List, Optional, TextIO

from envguard.check import Finding


def findings_have_errors(findings: Iterable[Finding], *, strict: bool) -> bool:
    for finding in findings:
        if finding.severity == "error":
            return True
        if strict and finding.severity == "warning":
            return True
    return False


def render_human(
    findings: List[Finding],
    *,
    env_label: str,
    example_label: str,
    stream: Optional[TextIO] = None,
    color: Optional[bool] = None,
) -> str:
    stream = stream or sys.stdout
    use_color = _use_color(stream) if color is None else color
    errors = [item for item in findings if item.severity == "error"]
    warnings = [item for item in findings if item.severity == "warning"]

    lines: List[str] = []
    if not findings:
        lines.append(f"envguard: {env_label} matches {example_label}")
    else:
        lines.append(
            f"envguard: {len(errors)} error(s), {len(warnings)} warning(s) "
            f"comparing {env_label} with {example_label}"
        )
        lines.append("")
        for finding in findings:
            lines.append(_format_finding(finding, use_color=use_color))

    text = "\n".join(lines) + "\n"
    return text


def render_json(
    findings: List[Finding],
    *,
    ok: bool,
    exit_code: int,
    env_label: str,
    example_label: str,
    source: str,
    error: Optional[str] = None,
) -> str:
    payload = {
        "ok": ok,
        "exit_code": exit_code,
        "source": source,
        "env": env_label,
        "example": example_label,
        "error": error,
        "summary": {
            "errors": sum(1 for item in findings if item.severity == "error"),
            "warnings": sum(1 for item in findings if item.severity == "warning"),
        },
        "findings": [item.to_dict() for item in findings],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _format_finding(finding: Finding, *, use_color: bool) -> str:
    severity = finding.severity.upper().ljust(7)
    if use_color:
        if finding.severity == "error":
            severity = f"\033[31m{severity}\033[0m"
        elif finding.severity == "warning":
            severity = f"\033[33m{severity}\033[0m"
    code = finding.code.ljust(18)
    key = (finding.key or "-").ljust(24)
    return f"{severity} {code} {key} {finding.message}"


def _use_color(stream: TextIO) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("ENVGUARD_FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()
