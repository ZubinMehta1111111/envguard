"""Command-line interface for envguard."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional, Sequence, TextIO

from envguard import __version__
from envguard.check import Finding, check_files, check_process_env
from envguard.parser import ParsedFile, parse_env_text
from envguard.report import findings_have_errors, render_human, render_json

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_USAGE = 2


class EnvguardError(Exception):
    """Operational error whose message is safe to show (no variable values)."""

    def __init__(self, message: str, exit_code: int = EXIT_USAGE) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        return _main(argv)
    except EnvguardError as exc:
        return _fail_operational(exc.message, exc.exit_code, argv)
    except BrokenPipeError:
        return EXIT_OK
    except Exception:
        # Never echo exception text: it could theoretically include file content.
        sys.stderr.write("envguard: internal error\n")
        return EXIT_USAGE


def _main(argv: Optional[Sequence[str]]) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.from_env and args.env != ".env":
        raise EnvguardError("use either --from-env or --env, not both")

    example_path = Path(args.example)
    example = _load_parsed(example_path)

    if args.from_env:
        findings = check_process_env(example, os.environ, strict=args.strict)
        env_label = "process environment"
        source = "process"
    else:
        env_path = Path(args.env)
        env = _load_parsed(env_path)
        findings = check_files(example, env, strict=args.strict)
        env_label = str(env_path)
        source = "file"

    ok = findings_ok(findings, strict=args.strict)
    exit_code = EXIT_OK if ok else EXIT_PROBLEMS
    _emit(
        findings,
        ok=ok,
        exit_code=exit_code,
        env_label=env_label,
        example_label=str(example_path),
        source=source,
        json_mode=args.json,
        no_color=args.no_color,
    )
    return exit_code


def findings_ok(findings: List[Finding], *, strict: bool) -> bool:
    return not findings_have_errors(findings, strict=strict)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envguard",
        description=(
            "Compare a .env file with .env.example and report problems by "
            "variable name and line number. Values are never printed."
        ),
    )
    parser.add_argument(
        "--env",
        default=".env",
        metavar="PATH",
        help="path to the .env file (default: .env)",
    )
    parser.add_argument(
        "--example",
        default=".env.example",
        metavar="PATH",
        help="path to the .env.example file (default: .env.example)",
    )
    parser.add_argument(
        "--from-env",
        action="store_true",
        help="validate the current process environment instead of a .env file",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat extra keys that are not in .env.example as errors",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="write a JSON report to stdout",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable ANSI colors in human-readable output",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"envguard {__version__}",
    )
    return parser


def _load_parsed(path: Path) -> ParsedFile:
    if path.exists() and path.is_dir():
        raise EnvguardError(f"not a file: {path}")
    text = _read_text(path)
    return parse_env_text(text, path=str(path))


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise EnvguardError(f"file not found: {path}")
    except IsADirectoryError:
        raise EnvguardError(f"not a file: {path}")
    except UnicodeDecodeError:
        raise EnvguardError(f"file is not valid UTF-8: {path}")
    except OSError:
        raise EnvguardError(f"cannot read file: {path}")


def _emit(
    findings: List[Finding],
    *,
    ok: bool,
    exit_code: int,
    env_label: str,
    example_label: str,
    source: str,
    json_mode: bool,
    no_color: bool,
    error: Optional[str] = None,
    stream: Optional[TextIO] = None,
) -> None:
    out = stream or sys.stdout
    if json_mode:
        out.write(
            render_json(
                findings,
                ok=ok,
                exit_code=exit_code,
                env_label=env_label,
                example_label=example_label,
                source=source,
                error=error,
            )
        )
        return
    if error:
        sys.stderr.write(f"envguard: {error}\n")
        return
    color = False if no_color else None
    out.write(
        render_human(
            findings,
            env_label=env_label,
            example_label=example_label,
            stream=out,
            color=color,
        )
    )


def _fail_operational(message: str, exit_code: int, argv: Optional[Sequence[str]]) -> int:
    json_mode = _argv_wants_json(argv)
    example_label = ".env.example"
    env_label = ".env"
    source = "file"
    if json_mode:
        sys.stdout.write(
            render_json(
                [],
                ok=False,
                exit_code=exit_code,
                env_label=env_label,
                example_label=example_label,
                source=source,
                error=message,
            )
        )
    else:
        sys.stderr.write(f"envguard: {message}\n")
    return exit_code


def _argv_wants_json(argv: Optional[Sequence[str]]) -> bool:
    args = list(argv) if argv is not None else sys.argv[1:]
    return "--json" in args
