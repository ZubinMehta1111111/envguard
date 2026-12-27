"""Parse .env files without putting values into diagnostics.

Values are kept in memory so the checker can compare them. Parse issues
record only a line number, an optional key name, and a short reason code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
DIRECTIVE_PREFIX = "envguard:"
KNOWN_FLAGS = frozenset({"required", "optional", "default"})
KNOWN_TYPES = frozenset({"integer", "boolean", "url", "port"})
KNOWN_DIRECTIVES = KNOWN_FLAGS | KNOWN_TYPES


@dataclass
class ParseIssue:
    """A problem found while reading a file. Never stores a variable value."""

    line: int
    code: str
    key: Optional[str] = None
    detail: Optional[str] = None


@dataclass
class Entry:
    """One assignment. ``value`` is private to the checker and must not be printed."""

    key: str
    value: str
    line: int
    directives: Tuple[str, ...] = ()


@dataclass
class ParsedFile:
    path: str
    entries: Dict[str, Entry] = field(default_factory=dict)
    order: List[str] = field(default_factory=list)
    issues: List[ParseIssue] = field(default_factory=list)
    duplicates: Dict[str, List[int]] = field(default_factory=dict)


def parse_env_text(text: str, path: str = "<memory>") -> ParsedFile:
    """Parse dotenv text. ``text`` may use LF or CRLF line endings."""

    parsed = ParsedFile(path=path)
    pending: List[str] = []
    seen_lines: Dict[str, List[int]] = {}

    # splitlines() drops the newline characters and accepts CR, LF, and CRLF.
    lines = text.splitlines()
    for index, raw in enumerate(lines, start=1):
        line = raw[:-1] if raw.endswith("\r") else raw
        stripped = line.strip()

        if not stripped:
            continue

        if stripped.startswith("#"):
            pending.extend(_directives_from_comment(stripped[1:], index, parsed))
            continue

        result = _parse_assignment(stripped)
        if result is None:
            parsed.issues.append(ParseIssue(line=index, code="malformed"))
            pending = []
            continue

        key, value, inline_comment, error = result
        if error:
            parsed.issues.append(
                ParseIssue(line=index, code="malformed", key=key if _safe_key(key) else None)
            )
            pending = []
            continue

        if not KEY_RE.match(key):
            parsed.issues.append(ParseIssue(line=index, code="malformed"))
            pending = []
            continue

        directives = list(pending)
        pending = []
        if inline_comment:
            directives.extend(
                _directives_from_comment(inline_comment, index, parsed, key=key)
            )

        unknown = [item for item in directives if item not in KNOWN_DIRECTIVES]
        for item in unknown:
            parsed.issues.append(
                ParseIssue(
                    line=index,
                    code="unknown_directive",
                    key=key,
                    detail=item,
                )
            )
        directives = [item for item in directives if item in KNOWN_DIRECTIVES]
        conflict = _directive_conflict(directives)
        if conflict:
            parsed.issues.append(
                ParseIssue(
                    line=index,
                    code="directive_conflict",
                    key=key,
                    detail=conflict,
                )
            )

        seen_lines.setdefault(key, []).append(index)
        entry = Entry(
            key=key,
            value=value,
            line=index,
            directives=tuple(_unique(directives)),
        )
        if key not in parsed.entries:
            parsed.order.append(key)
        parsed.entries[key] = entry

    for key, line_numbers in seen_lines.items():
        if len(line_numbers) > 1:
            parsed.duplicates[key] = line_numbers
            parsed.issues.append(
                ParseIssue(line=line_numbers[0], code="duplicate", key=key)
            )

    return parsed


def _safe_key(key: Optional[str]) -> bool:
    return bool(key) and bool(KEY_RE.match(key))


def _unique(items: Sequence[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _directive_conflict(directives: Sequence[str]) -> Optional[str]:
    flags = set(directives)
    if "required" in flags and "optional" in flags:
        return "required/optional"
    types = [item for item in directives if item in KNOWN_TYPES]
    if len(set(types)) > 1:
        return "multiple types"
    return None


def _directives_from_comment(
    comment: str,
    line: int,
    parsed: ParsedFile,
    key: Optional[str] = None,
) -> List[str]:
    text = comment.strip()
    if not text.lower().startswith(DIRECTIVE_PREFIX):
        return []
    payload = text[len(DIRECTIVE_PREFIX) :].strip()
    if not payload:
        parsed.issues.append(
            ParseIssue(line=line, code="unknown_directive", key=key, detail="empty")
        )
        return []
    parts = [part.strip().lower() for part in re.split(r"[,\s]+", payload) if part.strip()]
    return parts


def _parse_assignment(
    line: str,
) -> Optional[Tuple[str, str, Optional[str], Optional[str]]]:
    """Return (key, value, inline_comment, error) or None if the line is not an assignment."""

    rest = line
    if rest.startswith("export") and (len(rest) == 6 or rest[6].isspace()):
        rest = rest[6:].lstrip()
        if not rest:
            return None

    if "=" not in rest:
        return None

    key_part, value_part = rest.split("=", 1)
    key = key_part.strip()
    if not key:
        return ("", "", None, "malformed")

    value, comment, error = _parse_value(value_part)
    return (key, value, comment, error)


def _parse_value(raw: str) -> Tuple[str, Optional[str], Optional[str]]:
    text = raw.lstrip()
    if not text:
        return ("", None, None)

    if text[0] in {'"', "'"}:
        return _parse_quoted(text, text[0])

    return _parse_unquoted(text)


def _parse_unquoted(text: str) -> Tuple[str, Optional[str], Optional[str]]:
    comment = None
    value = text
    # An unquoted value ends at a '#' that is preceded by whitespace, or at a
    # leading '#' (empty value followed by a comment).
    if text.startswith("#"):
        return ("", text[1:].strip(), None)

    match = re.search(r"\s+#", text)
    if match:
        value = text[: match.start()]
        comment = text[match.end() :].strip()
    return (value.rstrip(), comment, None)


def _parse_quoted(text: str, quote: str) -> Tuple[str, Optional[str], Optional[str]]:
    chars: List[str] = []
    i = 1
    length = len(text)
    closed = False
    while i < length:
        ch = text[i]
        if quote == '"' and ch == "\\" and i + 1 < length:
            nxt = text[i + 1]
            escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
            chars.append(escapes.get(nxt, nxt))
            i += 2
            continue
        if ch == quote:
            closed = True
            i += 1
            break
        chars.append(ch)
        i += 1

    if not closed:
        return ("", None, "unclosed")

    remainder = text[i:].strip()
    comment = None
    if remainder:
        if remainder.startswith("#"):
            comment = remainder[1:].strip()
        else:
            return ("", None, "trailing")
    return ("".join(chars), comment, None)
