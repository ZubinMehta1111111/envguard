"""Shared helpers for envguard tests. Sample values are obviously fake."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

# Unique canaries used to prove values never appear in any output.
CANARY = "EGCANARY_do_not_leak_7c1e9b"
CANARY_TWO = "EGCANARY_second_value_aa91ff"
FAKE_SECRET = "fake-secret-not-real-0000"
FAKE_PLACEHOLDER = "replace-me-placeholder"

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def env_with_pythonpath(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    merged = os.environ.copy()
    current = merged.get("PYTHONPATH", "")
    merged["PYTHONPATH"] = str(SRC) if not current else str(SRC) + os.pathsep + current
    merged["NO_COLOR"] = "1"
    if extra:
        merged.update(extra)
    return merged


def run_module(
    args: Sequence[str],
    *,
    cwd: Path,
    extra_env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "envguard", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=env_with_pythonpath(extra_env),
    )


def write(path: Path, content: str, *, newline: Optional[str] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if newline is None:
        path.write_text(content, encoding="utf-8")
        return
    path.write_bytes(content.replace("\n", newline).encode("utf-8"))


def assert_no_values(test, *texts: str, values: Optional[Iterable[str]] = None) -> None:
    blocked: List[str] = [CANARY, CANARY_TWO, FAKE_SECRET, FAKE_PLACEHOLDER]
    if values:
        blocked.extend(values)
    for text in texts:
        for value in blocked:
            test.assertNotIn(
                value,
                text,
                msg="variable value leaked into command output",
            )
