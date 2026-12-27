# Security

envguard is built to inspect environment files **without revealing their values**. Reports include variable names and line numbers only. The tool works offline and makes no network calls.

## Reporting a vulnerability

If you find a way for envguard to print, log, or include a variable value in any output, please report it privately through GitHub Security Advisories for this repository:

https://github.com/ZubinMehta1111111/envguard/security/advisories/new

Do **not** paste real `.env` values, tokens, or production secrets into a public issue. A redacted description and a reproduction that uses fake values is enough.

## What to expect

- We will acknowledge the report and investigate.
- If the issue is confirmed, we will ship a fix and credit the reporter if they want that.

## Safe use

- Keep real secrets in `.env` (or the process environment), not in `.env.example`.
- Do not commit `.env` files. This repository's `.gitignore` ignores them.
- Treat CI logs as public: envguard is designed so those logs stay free of values, but other tools in the same job may not be.
