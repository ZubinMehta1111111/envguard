# Contributing

Thanks for helping improve envguard.

## Development setup

```bash
git clone https://github.com/ZubinMehta1111111/envguard.git
cd envguard
python -m pip install -e .
```

envguard uses only the Python standard library at runtime. Tests use `unittest`.

## Run tests

```bash
python -m unittest discover -s tests -t . -v
```

## Ground rules

- Never print, log, or serialize environment variable values. Reports may include key names, file paths, and line numbers only.
- Keep the tool small. Prefer a clear check over a new feature.
- Use obviously fake sample values in tests and docs (`fake-secret-not-real-0000`, `replace-me`).
- Support Python 3.9+ on Linux, macOS, and Windows.
- Add or update tests for every behavior change, including a no-leak check when you touch output.

## Pull requests

1. Fork the repository and create a branch.
2. Make the change and run the tests.
3. Open a pull request that explains the problem and the fix.

By contributing, you agree that your work is licensed under the MIT License.
