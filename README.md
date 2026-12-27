# envguard

Validate a `.env` file against `.env.example` and report problems **by variable name and line number only**. envguard never prints, logs, or serializes variable values — including in error messages, JSON output, and parse failures. It runs fully offline and makes no network calls.

Teams keep `.env.example` in git and a private `.env` with real values. Those files drift. Apps then fail at runtime because a variable is missing, empty, duplicated, or still set to the example placeholder. envguard catches that in local checks, pre-commit, and CI without putting secrets in the terminal or the build log.

## Install

envguard is not published on PyPI. Install it from this GitHub repository.

Requires Python 3.9 or newer. Runtime dependencies: none (standard library only).

```bash
pip install git+https://github.com/ZubinMehta1111111/envguard.git
```

Or with [pipx](https://pipx.pypa.io/):

```bash
pipx install git+https://github.com/ZubinMehta1111111/envguard.git
```

From a clone:

```bash
git clone https://github.com/ZubinMehta1111111/envguard.git
cd envguard
pip install .
```

After install, both of these work:

```bash
envguard --help
python -m envguard --help
```

## Quick start

Create a committed example file with **fake placeholder values**, not real secrets:

```bash
# .env.example
# Database URL for local development
DATABASE_URL=postgres://user:replace-me@localhost:5432/app

API_KEY=replace-me

# envguard: default, port
PORT=3000

# envguard: default, boolean
DEBUG=false

# envguard: optional
SENTRY_DSN=
```

Create your private `.env` (this file should stay out of git):

```bash
# .env
DATABASE_URL=postgres://user:fake-secret-not-real-0000@localhost:5432/app
API_KEY=fake-secret-not-real-0000
PORT=3000
DEBUG=false
```

Run the check from the project directory:

```bash
envguard
```

Successful output:

```
envguard: .env matches .env.example
```

If `.env` still has the example API key, is missing `DATABASE_URL`, and contains an extra name:

```bash
# .env
API_KEY=replace-me
PORT=3000
DEBUG=false
LEGACY_FLAG=1
```

envguard reports:

```
envguard: 2 error(s), 1 warning(s) comparing .env with .env.example

ERROR   missing            DATABASE_URL             DATABASE_URL is missing (declared in .env.example line 2)
ERROR   placeholder        API_KEY                  API_KEY is still set to the .env.example placeholder (.env line 1)
WARNING extra              LEGACY_FLAG              LEGACY_FLAG is not listed in .env.example (.env line 4)
```

No value from either file appears in that report.

## What it checks

| Check | Default severity | Meaning |
| --- | --- | --- |
| `missing` | error | A required key from `.env.example` is absent |
| `empty` | error | A key is present but its value is empty |
| `placeholder` | error | The value is identical to the non-empty value in `.env.example` |
| `duplicate` | error | The same key is assigned more than once |
| `malformed` | error | A line is not a valid assignment |
| `invalid` | error | A value fails a declared type (`integer`, `boolean`, `url`, `port`) |
| `unknown_directive` | error | An `# envguard:` comment uses an unknown word |
| `directive_conflict` | error | Conflicting directives such as `required` and `optional` |
| `extra` | warning | A key exists in `.env` but not in `.env.example` |

`--strict` promotes `extra` warnings to errors.

Keys are **required** unless marked optional. Optional keys may be omitted. If an optional key is present, it is still checked for empty values, leftover placeholders, and types.

A leftover placeholder is reported when the parsed `.env` value equals the parsed `.env.example` value and the example value is not empty. Mark intentional shared defaults with `# envguard: default` so matching values are allowed. Empty example values (`API_KEY=`) are normal and are not treated as placeholders.

## `.env` syntax

envguard accepts common dotenv syntax:

- blank lines and `#` comments
- `export KEY=value`
- single-quoted and double-quoted values
- inline comments (`KEY=value # comment`)
- CRLF or LF line endings
- UTF-8 files, including a leading BOM

Spaces around `=` are allowed. In unquoted values, a `#` starts a comment only when it is at the beginning of the value or preceded by whitespace.

Malformed lines are reported by line number. The line text is never echoed.

## Example-file directives

`.env.example` stays a valid `.env` file. Expectations are ordinary comments:

```bash
# envguard: optional
SENTRY_DSN=

# envguard: integer, port
# envguard: default
PORT=3000

DEBUG=false # envguard: boolean, default

# envguard: url
PUBLIC_URL=https://app.example.invalid
```

A directive comment applies to the next assignment. The same words may appear in an inline comment on the assignment line.

| Directive | Effect |
| --- | --- |
| `required` | Key must be present (this is the default) |
| `optional` | Key may be omitted |
| `default` | The example value is a real default; matching it is allowed |
| `integer` | Value must be an optional leading `-` followed by digits |
| `boolean` | Value must be one of `true`, `false`, `1`, `0`, `yes`, `no`, `on`, `off` (any case) |
| `url` | Value must be an absolute URL with a scheme and host |
| `port` | Value must be an integer from 1 to 65535 |

Separate words with spaces or commas. Use at most one type per key. Do not combine `required` and `optional`.

## Options

```
usage: envguard [-h] [--env PATH] [--example PATH] [--from-env] [--strict]
                [--json] [--no-color] [--version]
```

| Option | Description |
| --- | --- |
| `--env PATH` | Path to the `.env` file (default: `.env`) |
| `--example PATH` | Path to the example file (default: `.env.example`) |
| `--from-env` | Validate the current process environment instead of a `.env` file |
| `--strict` | Treat extra keys as errors |
| `--json` | Write a JSON report to stdout |
| `--no-color` | Disable ANSI colors |
| `--version` | Print the version and exit |
| `-h`, `--help` | Show help and exit |

`--from-env` and a custom `--env` path cannot be used together. In `--from-env` mode, extra keys are not reported: a process environment always contains unrelated variables such as `PATH`. Duplicate and malformed checks apply only to files.

## JSON output

```bash
envguard --json
```

```json
{
  "env": ".env",
  "error": null,
  "example": ".env.example",
  "exit_code": 1,
  "findings": [
    {
      "code": "missing",
      "example_line": 2,
      "key": "DATABASE_URL",
      "message": "DATABASE_URL is missing (declared in .env.example line 2)",
      "severity": "error"
    },
    {
      "code": "placeholder",
      "env_line": 1,
      "example_line": 4,
      "key": "API_KEY",
      "message": "API_KEY is still set to the .env.example placeholder (.env line 1)",
      "severity": "error"
    },
    {
      "code": "extra",
      "env_line": 4,
      "key": "LEGACY_FLAG",
      "message": "LEGACY_FLAG is not listed in .env.example (.env line 4)",
      "severity": "warning"
    }
  ],
  "ok": false,
  "source": "file",
  "summary": {
    "errors": 2,
    "warnings": 1
  }
}
```

JSON objects contain key names, line numbers, codes, and messages. They do not contain variable values.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | No errors. Warnings about extra keys are allowed unless `--strict` is set |
| `1` | One or more errors (or extra-key warnings in `--strict` mode) |
| `2` | Usage problem or a file could not be read (missing path, not UTF-8, and similar) |

These codes are suitable for CI jobs and pre-commit hooks.

## CI and pre-commit

GitHub Actions, checking the process environment that the job already provides:

```yaml
- name: Install envguard
  run: pip install git+https://github.com/ZubinMehta1111111/envguard.git
- name: Validate environment
  run: envguard --from-env --example .env.example --strict
```

If the job writes a `.env` file instead:

```yaml
- run: envguard --env .env --example .env.example --strict
```

[pre-commit](https://pre-commit.com/) configuration:

```yaml
repos:
  - repo: https://github.com/ZubinMehta1111111/envguard
    rev: v0.1.0
    hooks:
      - id: envguard
```

Until a `v0.1.0` tag exists, pin `rev` to a commit SHA on `main`. The hook runs `envguard` in the project root and does not pass file contents on the command line.

## Privacy

- Reports mention **names and line numbers**, never values.
- Parse failures do not echo the offending line.
- The test suite includes cases that fail if a canary value appears on stdout, stderr, or in JSON.
- envguard does not open network connections.

Do not put real secrets in `.env.example`. That file is meant to be committed.

## Development

```bash
git clone https://github.com/ZubinMehta1111111/envguard.git
cd envguard
python -m pip install -e .
python -m unittest discover -s tests -t . -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT. Copyright (c) 2026 Zubin Mehta. See [LICENSE](LICENSE).
